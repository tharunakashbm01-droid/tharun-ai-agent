"""Tavily web search client with bounded offline mock results."""
from __future__ import annotations

import hashlib
import re
import time
from typing import Callable

import requests

from .safety import redact_secrets, sanitize_source


class SearchError(RuntimeError):
    pass


def _post_json(url: str, payload: dict, timeout: int = 25) -> dict:
    last_err = None
    for attempt in range(1, 4):
        try:
            resp = requests.post(url, json=payload, timeout=timeout)
        except Exception as exc:
            last_err = exc
            if attempt < 3:
                time.sleep(0.8 * attempt)
            continue
        if resp.status_code >= 400:
            err = SearchError(f"Tavily HTTP {resp.status_code}: {redact_secrets(resp.text[:300])}")
            if resp.status_code < 500 and resp.status_code not in {408, 429}:
                raise err
            last_err = err
            if attempt < 3:
                time.sleep(0.8 * attempt)
            continue
        try:
            return resp.json()
        except Exception as exc:
            last_err = exc
            if attempt < 3:
                time.sleep(0.8 * attempt)
    raise SearchError(f"Tavily unavailable after 3 attempts: {redact_secrets(str(last_err))}")


def _mock_results(query: str, limit: int) -> list[dict]:
    q = query[:90]
    base = f"https://example.com/{hashlib.md5(query.encode()).hexdigest()[:10]}"
    return [
        sanitize_source(
            f"[MOCK SOURCE {i}] {q}",
            f"{base}/{i}",
            f"This is mock web-search data (no network call was made) for the query: {q}. "
            f"Point {i}: Shanghai has a large AI research ecosystem, active universities, "
            f"and growing industry adoption. Treat these statements as illustrative examples "
            f"that must be verified with live sources before use.",
        )
        for i in range(1, limit + 1)
    ]


def web_search(query: str, api_key: str, limit: int,
               on_log: Callable[[str], None] | None = None,
               mock: bool = False) -> list[dict]:
    query = re.sub(r"\s+", " ", query or "").strip()[:300]
    if not query:
        return []
    if mock:
        if on_log:
            on_log("[MOCK] Web search simulated; results are synthetic.")
        return _mock_results(query, limit)
    data = _post_json(
        "https://api.tavily.com/search",
        {
            "api_key": api_key,
            "query": query,
            "max_results": limit,
            "search_depth": "basic",
            "include_answer": False,
            "include_raw_content": False,
        },
    )
    results = []
    for item in data.get("results", [])[:limit]:
        clean = sanitize_source(
            str(item.get("title", "")),
            str(item.get("url", "")),
            str(item.get("content", "")),
        )
        if clean:
            clean["score"] = float(item.get("score", 0) or 0)
            results.append(clean)
    if on_log:
        on_log(f"Search returned {len(results)} usable source(s).")
    return results
