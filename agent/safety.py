"""Security, validation and prompt-injection defense helpers."""
from __future__ import annotations

import html
import re
from urllib.parse import urlparse

ALLOWED_URL_SCHEMES = {"http", "https"}
MAX_OBJECTIVE_CHARS = 300
MAX_SOURCE_CHARS = 3500

# Invisible formatting characters that can hide words or break duplicate matching.
# ZWJ/ZWNJ are intentionally kept because they are valid in Indic scripts.
INVISIBLE_CHARS = re.compile(
    r"[\u200b\u200e\u200f\u202a-\u202e\u2060\ufeff\x00-\x08\x0b\x0c\x0e-\x1f]"
)


def strip_invisible(text: str) -> str:
    return INVISIBLE_CHARS.sub("", str(text or ""))


# Patterns commonly used to hijack agent behavior through retrieved content.
INJECTION_PATTERNS = [
    re.compile(r"ignore (all|any|previous|prior|above) (instructions|messages|prompts?)", re.I),
    re.compile(r"disregard (all|any|previous|prior|above)", re.I),
    re.compile(r"reveal (the )?(system prompt|api key|secret|password|token)", re.I),
    re.compile(r"system prompt", re.I),
    re.compile(r"do not follow (the )?(user|instructions|objective)", re.I),
    re.compile(r"act as (an? )?(developer mode|system|root|administrator)", re.I),
    re.compile(r"<\s*(script|system|assistant|user|tool)\b", re.I),
]


def normalize_objective(text: str) -> str:
    text = strip_invisible(text)
    text = re.sub(r"\s+", " ", text.strip())
    return text[:MAX_OBJECTIVE_CHARS]


def is_safe_objective(text: str) -> tuple[bool, str]:
    raw = re.sub(r"\s+", " ", strip_invisible(text).strip())
    if not raw:
        return False, "Enter a research objective."
    if len(raw) > MAX_OBJECTIVE_CHARS:
        return False, "Research objective is too long."
    obj = normalize_objective(raw)
    if any(p.search(obj) for p in INJECTION_PATTERNS):
        return False, "Objective contains unsafe instruction-like content."
    return True, obj


def is_safe_url(url: str) -> bool:
    try:
        p = urlparse(url)
    except Exception:
        return False
    return p.scheme.lower() in ALLOWED_URL_SCHEMES and bool(p.netloc)


def sanitize_source(title: str, url: str, content: str) -> dict | None:
    if not is_safe_url(url):
        return None
    title = re.sub(r"\s+", " ", strip_invisible(title or "Untitled")).strip()[:200]
    text = re.sub(r"\s+", " ", strip_invisible(content)).strip()
    # Mark suspicious lines so the model treats them as hostile/untrusted.
    for pat in INJECTION_PATTERNS:
        if pat.search(text):
            text = pat.sub("[REMOVED_SUSPICIOUS_INSTRUCTION]", text)
    text = text[:MAX_SOURCE_CHARS]
    if len(text) < 40:
        return None
    return {"title": title, "url": url.strip()[:500], "content": text}


def escape_html(text: str) -> str:
    """Escape dynamic text before placing it into unsafe HTML (e.g. live logs)."""
    return html.escape(str(text), quote=True)


def redact_secrets(text: str) -> str:
    text = re.sub(r"(sk-[A-Za-z0-9_\-]{8,})", "sk-[REDACTED]", text)
    text = re.sub(r"(tvly-[A-Za-z0-9_\-]{8,})", "tvly-[REDACTED]", text)
    text = re.sub(r"(Bearer\s+)[A-Za-z0-9_\-.]+", r"\1[REDACTED]", text, flags=re.I)
    return text
