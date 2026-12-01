"""Tests for the multilingual voice chat helpers."""
from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agent import voice  # noqa: E402
from agent.config import load_config  # noqa: E402


class FakeResponse:
    def __init__(self, status: int, payload: dict, text: str = ""):
        self.status_code = status
        self._payload = payload
        self.text = text or str(payload)

    def json(self) -> dict:
        return self._payload


def test_voice_component_status_variable_is_safe():
    html = (ROOT / "voice_component" / "index.html").read_text(encoding="utf-8")
    assert "var status =" not in html
    assert "statusEl.textContent" in html
    assert "speechSynthesis.resume()" in html
    assert "Enable sound" in html
    assert "repeatBtn.disabled" not in html


def test_language_coverage():
    for name in ("English (US)", "English (UK)", "Tamil", "Hindi", "Spanish", "French", "German"):
        assert name in voice.LANGUAGES
        assert voice.LANGUAGES[name]["tts"]
        assert voice.LANGUAGES[name]["stt"]
        assert voice.LANGUAGES[name]["mock"]
        assert voice.LANGUAGES[name]["slang"]


def test_reply_styles_change_mock_output():
    cfg = replace(load_config(), force_mock=True)
    clear = voice.chat_reply("What is the weather?", "English (US)", "", cfg, style="Clear")
    quick = voice.chat_reply("What is the weather?", "English (US)", "", cfg, style="Quick")
    slang = voice.chat_reply("What is the weather?", "English (US)", "", cfg, style="Slang")
    assert len(quick) < len(clear)
    assert slang.startswith("Got it")


def test_mock_reply_is_localized():
    cfg = replace(load_config(), force_mock=True)
    assert "breakthrough" in voice.chat_reply("Any breakthroughs?", "English (US)", "", cfg).lower()
    assert "நீங்கள் கூறியது" in voice.chat_reply("வணக்கம்", "Tamil", "", cfg)
    assert "आपने कहा" in voice.chat_reply("नमस्ते", "Hindi", "", cfg)


def test_speak_html_is_escaped_and_multilingual():
    html = voice.speak_html('<script>alert("x")</script>', "Tamil")
    assert "speechSynthesis.speak" in html
    assert '"lang": "ta-IN"' in html
    assert "&lt;script&gt;" in html
    assert "\\u003c" in html


def test_mock_transcription_is_blocked():
    cfg = replace(load_config(), force_mock=True)
    with pytest.raises(voice.VoiceError):
        voice.transcribe_audio(b"audio", "Hindi", cfg)


def test_live_transcription_request_shape(monkeypatch):
    calls = []

    def fake_post(url, headers=None, files=None, data=None, timeout=None):
        calls.append((url, headers, files, data, timeout))
        return FakeResponse(200, {"text": "hello from mic"})

    monkeypatch.setattr(voice.requests, "post", fake_post)
    cfg = replace(load_config(), force_mock=False, llm_api_key="sk-test")
    text = voice.transcribe_audio(b"audio-bytes", "Tamil", cfg)
    assert text == "hello from mic"
    url, headers, files, data, timeout = calls[0]
    assert url.endswith("/audio/transcriptions")
    assert headers["Authorization"] == "Bearer sk-test"
    assert files["file"][0] == "voice.webm"
    assert data["language"] == "ta"
    assert data["model"] == cfg.stt_model
