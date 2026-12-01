"""Configuration loaded only from environment variables. Keys are never logged."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def _get(name: str, default: str = "") -> str:
    """Read config from the environment, then Streamlit Cloud secrets.

    Local development uses .env/environment variables. Public Streamlit deployments
    use the dashboard's Secrets panel, which is never committed to GitHub.
    """
    value = os.getenv(name, "").strip()
    if value:
        return value
    try:
        import streamlit as st

        if name in st.secrets:
            secret = str(st.secrets[name]).strip()
            if secret:
                return secret
    except Exception:
        pass
    return default


def _flag(name: str, default: bool = False) -> bool:
    return _get(name, "1" if default else "0").lower() in {"1", "true", "yes", "on"}


def _int(name: str, default: int, low: int, high: int) -> int:
    try:
        value = int(_get(name, str(default)))
    except ValueError:
        return default
    return max(low, min(high, value))


@dataclass(frozen=True)
class Config:
    llm_api_key: str
    llm_base_url: str
    llm_model: str
    stt_model: str
    tavily_api_key: str
    force_mock: bool
    require_login: bool
    signup_enabled: bool
    max_steps: int
    max_results_per_query: int
    max_queries_per_step: int
    max_runtime_seconds: int
    knowledge_refresh_hours: int
    knowledge_max_items: int
    knowledge_auto_refresh: bool
    knowledge_feeds: tuple[str, ...]
    db_path: Path
    reports_dir: Path

    @property
    def mock_llm(self) -> bool:
        return self.force_mock or not self.llm_api_key

    @property
    def mock_search(self) -> bool:
        return self.force_mock or not self.tavily_api_key

    @property
    def mode(self) -> str:
        if self.mock_llm and self.mock_search:
            return "MOCK (offline demo)"
        parts = []
        parts.append("mock LLM" if self.mock_llm else "live LLM")
        parts.append("mock search" if self.mock_search else "live search")
        return " + ".join(parts)


def _data_root() -> Path:
    """Use the project folder when writable, otherwise a writable home folder.

    Streamlit Community Cloud mounts the repository read-only, so runtime files
    such as the SQLite database and generated reports must live outside it.
    """
    override = os.getenv("THARUN_DATA_DIR", "").strip()
    if override:
        return Path(override).expanduser()
    try:
        probe = ROOT / ".tharun_write_test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return ROOT
    except OSError:
        return Path.home() / ".tharun_ai"


DEFAULT_KNOWLEDGE_FEEDS = (
    "https://news.google.com/rss/headlines/section/topic/WORLD?hl=en-US&gl=US&ceid=US:en",
    "https://news.google.com/rss/headlines/section/topic/TECHNOLOGY?hl=en-US&gl=US&ceid=US:en",
    "https://news.google.com/rss/headlines/section/topic/SCIENCE?hl=en-US&gl=US&ceid=US:en",
    "https://news.google.com/rss/headlines/section/topic/BUSINESS?hl=en-US&gl=US&ceid=US:en",
    "https://news.google.com/rss/headlines/section/topic/HEALTH?hl=en-US&gl=US&ceid=US:en",
    "https://news.google.com/rss/headlines/section/topic/ENVIRONMENT?hl=en-US&gl=US&ceid=US:en",
)


def _knowledge_feeds() -> tuple[str, ...]:
    raw = _get("KNOWLEDGE_FEEDS")
    if not raw:
        return DEFAULT_KNOWLEDGE_FEEDS
    feeds = tuple(url.strip() for url in raw.split(",") if url.strip())
    return feeds[:20] or DEFAULT_KNOWLEDGE_FEEDS


def load_config() -> Config:
    return Config(
        llm_api_key=_get("LLM_API_KEY"),
        llm_base_url=_get("LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/"),
        llm_model=_get("LLM_MODEL", "gpt-4o-mini"),
        stt_model=_get("STT_MODEL", "whisper-1"),
        tavily_api_key=_get("TAVILY_API_KEY"),
        force_mock=_flag("MOCK_MODE"),
        require_login=_flag("REQUIRE_LOGIN", default=True),
        signup_enabled=_flag("SIGNUP_ENABLED", default=True),
        max_steps=_int("MAX_STEPS", 5, 2, 5),
        max_results_per_query=_int("MAX_RESULTS_PER_QUERY", 2, 1, 5),
        max_queries_per_step=_int("MAX_QUERIES_PER_STEP", 2, 1, 3),
        max_runtime_seconds=_int("MAX_RUNTIME_SECONDS", 600, 60, 1800),
        knowledge_refresh_hours=_int("KNOWLEDGE_REFRESH_HOURS", 12, 1, 168),
        knowledge_max_items=_int("KNOWLEDGE_MAX_ITEMS", 400, 50, 2000),
        knowledge_auto_refresh=_flag("KNOWLEDGE_AUTO_REFRESH", default=True),
        knowledge_feeds=_knowledge_feeds(),
        db_path=_data_root() / "research_agent.db",
        reports_dir=_data_root() / "reports",
    )
