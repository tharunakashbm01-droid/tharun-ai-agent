"""Small, deterministic local answer engine for offline/mock mode.

This is not a general chatbot. It safely computes math, answers basic time/date
questions, and uses the local knowledge library for factual questions so mock
mode gives real answers instead of only canned demo text.
"""
from __future__ import annotations

import ast
import operator
import re
from datetime import datetime
from typing import Any

from . import db
from .config import Config
from .safety import strip_invisible

_BINOPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_UNARYOPS = {ast.UAdd: operator.pos, ast.USub: operator.neg}

_CLEAR = {
    "English (US)": "The answer is {a}.", "English (UK)": "The answer is {a}.",
    "Tamil": "பதில்: {a}.", "Hindi": "जवाब: {a}.", "Spanish": "La respuesta es {a}.",
    "French": "La réponse est {a}.", "German": "Die Antwort ist {a}.",
    "Japanese": "答えは {a} です。", "Chinese (Mandarin)": "答案是 {a}。",
    "Arabic": "الإجابة: {a}.", "Portuguese": "A resposta é {a}.",
    "Italian": "La risposta è {a}.", "Korean": "답은 {a} 입니다.",
    "Telugu": "సమాధానం: {a}.", "Bengali": "উত্তর: {a}.", "Urdu": "جواب: {a}.",
}
_SLANG = {
    "English (US)": "It's {a}.", "English (UK)": "It's {a}.",
    "Tamil": "அது {a} தான்.", "Hindi": "ये {a} है.", "Spanish": "Es {a}.",
    "French": "C'est {a}.", "German": "Ist {a}.", "Japanese": "{a}だよ。",
    "Chinese (Mandarin)": "就是 {a}。", "Arabic": "إنها {a}.",
    "Portuguese": "É {a}.", "Italian": "È {a}.", "Korean": "{a}야.",
    "Telugu": "అది {a}.",
}

_FACT_WORDS = (
    "what", "who", "when", "where", "why", "how", "explain", "define",
    "tell me about", "describe",
)
_TOPIC_STOPWORDS = {
    "the", "and", "for", "with", "from", "that", "this", "what", "who",
    "when", "where", "why", "how", "does", "about", "tell", "explain",
}


def _format_number(value: Any) -> str:
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if value.is_integer() and abs(value) < 1e15:
            return str(int(value))
        if abs(value) >= 1e15 or (0 < abs(value) < 0.0001):
            return f"{value:.6g}"
        return f"{value:.6f}".rstrip("0").rstrip(".")
    return str(value)


def _eval_node(node: ast.AST) -> Any:
    if isinstance(node, ast.Expression):
        return _eval_node(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _BINOPS:
        left = _eval_node(node.left)
        right = _eval_node(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 100:
            raise ValueError("power too large")
        result = _BINOPS[type(node.op)](left, right)
        if isinstance(result, (int, float)) and abs(result) > 1e15:
            raise ValueError("result too large")
        return result
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARYOPS:
        return _UNARYOPS[type(node.op)](_eval_node(node.operand))
    raise ValueError("unsupported expression")


def _extract_expression(text: str) -> str | None:
    value = strip_invisible(text).strip().lower()
    value = re.sub(r"^(hey|ok|okay|please|tharun)\s+", "", value).strip()
    value = re.sub(
        r"^(what is|whats|what's|calculate|compute|solve|find|answer|eval)\s+",
        "", value,
    ).strip()
    value = value.rstrip("?").strip()
    value = value.lstrip("=").strip()
    value = value.rstrip("=").strip()
    value = value.replace("×", "*").replace("÷", "/").replace("^", "**")
    value = re.sub(r"\s+", "", value)
    if not value or len(value) > 100:
        return None
    if not re.fullmatch(r"[0-9+\-*/().%]+", value):
        return None
    return value


def _wrap(answer: str, language: str, style: str) -> str:
    mode = str(style or "Clear").strip().lower()
    if mode == "quick":
        return answer
    template = _SLANG.get(language, "It's {a}.") if mode == "slang" \
        else _CLEAR.get(language, "The answer is {a}.")
    return template.format(a=answer)


def math_answer(question: str, language: str, style: str = "Clear") -> str | None:
    expression = _extract_expression(question)
    if not expression:
        return None
    try:
        tree = ast.parse(expression, mode="eval")
        value = _eval_node(tree)
    except Exception:
        return None
    return _wrap(_format_number(value), language, style)


def time_answer(question: str, language: str, style: str = "Clear") -> str | None:
    text = strip_invisible(question).strip().lower()
    if len(text) > 60 or re.search(r"\b(in|at)\s+[a-z]", text):
        return None
    now = datetime.now()
    if re.search(r"\b(time|clock)\b", text) or text in {"time", "what time"}:
        return _wrap(now.strftime("%H:%M"), language, style)
    if re.search(r"\b(date|today)\b", text) or text in {"date", "today"}:
        return _wrap(now.strftime("%d %b %Y"), language, style)
    return None


def knowledge_answer(question: str, language: str, config: Config,
                     style: str = "Clear") -> str | None:
    text = strip_invisible(question).strip().lower()
    if not any(text.startswith(word) or f" {word} " in f" {text} " for word in _FACT_WORDS):
        return None
    terms = [t for t in re.findall(r"[\w]{3,}", text) if t not in _TOPIC_STOPWORDS][:8]
    if len(terms) < 2:
        return None
    items = db.search_knowledge(config.db_path, text, limit=1)
    if not items:
        return None
    title = re.sub(r"<[^>]+>", " ", items[0].get("title", ""))
    summary = re.sub(r"<[^>]+>", " ", items[0].get("summary") or items[0].get("content") or "")
    summary = re.sub(r"\s+", " ", summary).strip()
    blob = f"{title} {summary}".lower()
    if sum(1 for term in terms if term in blob) < 2:
        return None
    if len(summary) < 40:
        return None
    sentences = re.split(r"(?<=[.!?])\s+", summary)[:2]
    fact = " ".join(sentences).strip()
    fact = fact[:180] if style == "quick" else fact[:420]
    title = items[0].get("title", "local knowledge")[:100]
    lead = _CLEAR.get(language, "The answer is {a}.").split("{a}")[0]
    return f"{lead}{fact} (Source: {title})"


def local_answer(question: str, language: str, style: str, config: Config,
                 allow_knowledge: bool = False) -> str | None:
    """Return a real local answer when possible, otherwise None."""
    mode = str(style or "Clear").strip().lower()
    for fn in (math_answer, time_answer):
        answer = fn(question, language, mode)
        if answer:
            return answer
    if allow_knowledge:
        return knowledge_answer(question, language, config, mode)
    return None
