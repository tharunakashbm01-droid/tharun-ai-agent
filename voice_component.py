"""Streamlit wrapper for the browser speech-recognition component."""
from __future__ import annotations

from pathlib import Path

import streamlit.components.v1 as components

_component = components.declare_component(
    "tharanu_ai_voice",
    path=str(Path(__file__).resolve().parent.parent / "voice_component"),
)


def voice_input(
    lang: str,
    reply: str = "",
    reply_ts: int = 0,
    key: str = "voice_mic",
) -> dict | None:
    """Return {'text': ...} or {'error': ...} after the user speaks.

    ``reply``/``reply_ts`` let the component speak THARUN AI's response
    automatically without a separate iframe or button click.
    """
    return _component(lang=lang, reply=reply, replyTs=reply_ts, key=key, default=None)
