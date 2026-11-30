"""OpenAI-compatible chat completions client with mock mode and retries."""
from __future__ import annotations

import json
import re
import time
from typing import Callable

import requests

from .safety import redact_secrets


class LLMError(RuntimeError):
    pass


def _post_json(url: str, headers: dict, payload: dict, timeout: int = 60) -> dict:
    last_err = None
    for attempt in range(1, 4):
        try:
            resp = requests.post(url, headers=headers, json=payload, timeout=timeout)
        except Exception as exc:
            last_err = exc
            if attempt < 3:
                time.sleep(1.0 * attempt)
            continue
        if resp.status_code >= 400:
            msg = redact_secrets(resp.text[:300])
            err = LLMError(f"LLM HTTP {resp.status_code}: {msg}")
            # Bad request/auth errors will never succeed on retry. Rate limits
            # and transient server errors are still worth retrying.
            if resp.status_code < 500 and resp.status_code not in {408, 429}:
                raise err
            last_err = err
            if attempt < 3:
                time.sleep(1.0 * attempt)
            continue
        try:
            return resp.json()
        except Exception as exc:
            last_err = exc
            if attempt < 3:
                time.sleep(1.0 * attempt)
    raise LLMError(str(last_err))


def _tagged(text: str, tag: str = "user_objective") -> str:
    match = re.search(rf"<{tag}>(.*?)</{tag}>", text or "", flags=re.S)
    return (match.group(1) if match else (text or "")).strip()[:300]


def _mock_plan(objective: str) -> dict:
    base = objective.strip()[:90]
    items = [
        ("Clarify scope and key questions", f"{base} overview"),
        ("Search web for authoritative sources", f"{base} research evidence"),
        ("Collect and analyze key findings", f"{base} key findings"),
    ]
    return {
        "steps": [
            {"title": title, "query": query} for title, query in items
        ]
    }


def _mock_search_queries(objective: str, step: str) -> list[str]:
    base = objective.strip()[:80]
    return [f"{base} {step}", f"{base} overview"][:2]


def _mock_report(objective: str, notes: list[dict]) -> str:
    bullets = []
    for n in notes[:6]:
        bullets.append(f"- **{n['title']}** ({n['url']}): {n['content'][:180]}")
    src = "\n".join(bullets) if bullets else "- No external sources were retrieved in mock mode."
    return (
        f"# THARUN AI Research Report (Mock Mode)\n\n"
        f"## Objective\n{objective}\n\n"
        f"## Key Findings (from collected notes)\n{src}\n\n"
        f"## Limitations\n- This output was generated in mock mode because LLM/search keys were not provided.\n"
        f"- Add API keys to `.env` to produce live AI planning and web research.\n\n"
        f"## Suggested Next Steps\n- Verify claims against original sources.\n- Expand search with narrower queries.\n- Add dates/recency checks before publication.\n"
    )


def chat_completion(base_url: str, api_key: str, model: str, messages: list[dict],
                    on_log: Callable[[str], None] | None = None,
                    mock: bool = False, mock_kind: str = "text") -> str:
    if mock:
        if on_log:
            on_log("[MOCK] LLM call simulated.")
        # Small deterministic responses for workflow stages.
        user_text = next((m["content"] for m in reversed(messages) if m.get("role") == "user"), "")
        if mock_kind == "plan":
            return json.dumps(_mock_plan(_tagged(user_text)))
        if mock_kind == "queries":
            step = _tagged(user_text, "plan_step") or "research"
            return json.dumps({"queries": _mock_search_queries(_tagged(user_text), step)})
        if mock_kind == "report":
            return "[MOCK REPORT BODY]"
        if mock_kind == "verify":
            return "PASS"
        return "MOCK_OK"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model,
        "messages": messages,
        "temperature": 0.2,
    }
    data = _post_json(f"{base_url}/chat/completions", headers, payload, timeout=60)
    try:
        return data["choices"][0]["message"]["content"]
    except Exception as exc:
        raise LLMError(f"Unexpected LLM response shape: {exc}")
