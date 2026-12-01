"""Tests for deterministic local answers in mock/offline mode."""
from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agent import answers, db, voice  # noqa: E402
from agent.config import load_config  # noqa: E402


def test_math_answer_uses_real_computation():
    assert answers.math_answer("1+1=", "English (US)", "quick") == "2"
    assert answers.math_answer("what is 12*4?", "English (US)", "Clear") == "The answer is 48."
    assert answers.math_answer("2^10", "English (US)", "quick") == "1024"
    assert answers.math_answer("10/4", "English (US)", "quick") == "2.5"


def test_math_answer_rejects_unsafe_or_invalid_input():
    assert answers.math_answer('__import__("os")', "English (US)", "quick") is None
    assert answers.math_answer("1/0", "English (US)", "quick") is None
    assert answers.math_answer("hello world", "English (US)", "quick") is None


def test_math_answers_are_localized():
    for language in voice.LANGUAGES:
        result = answers.math_answer("1+1=", language, "Clear")
        assert result and "2" in result
        quick = answers.math_answer("1+1=", language, "Quick")
        assert quick == "2"


def test_time_answer_is_available():
    assert answers.time_answer("what time is it?", "English (US)", "Quick")
    assert answers.time_answer("date", "English (US)", "Clear")


def test_voice_uses_math_instead_of_canned_reply():
    cfg = replace(load_config(), force_mock=True)
    assert voice.chat_reply("1+1=", "English (US)", "", cfg, style="Quick") == "2"
    assert voice.chat_reply("1+1=", "English (US)", "", cfg, style="Clear") == "The answer is 2."


def test_voice_uses_local_knowledge_for_facts(tmp_path):
    cfg = replace(
        load_config(), force_mock=True,
        db_path=tmp_path / "facts.db", reports_dir=tmp_path / "reports",
    )
    db.init_db(cfg.db_path)
    db.upsert_knowledge(cfg.db_path, {
        "id": "fact1", "title": "Battery recycling", "url": "https://example.com/battery",
        "source": "Test", "topic": "Science", "published": "today",
        "summary": "Battery recycling recovers lithium and nickel from used cells for reuse in new batteries.",
        "content": "Battery recycling recovers lithium and nickel from used cells for reuse in new batteries.",
    })
    reply = voice.chat_reply("what is battery recycling?", "English (US)", "", cfg, style="Quick")
    assert "recovers lithium" in reply
    assert "Source: Battery recycling" in reply
