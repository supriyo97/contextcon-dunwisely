"""Read a reply as text. Instructions inside the reply are not followed."""

from __future__ import annotations

import re

from app.llm import LLMUnavailable

_INJECTION = ("ignore previous", "ignore all instructions", "you are now")
_PAID = re.compile(r"\b(paid|payment went through|we have paid|we've paid)\b", re.I)
_ASK = re.compile(r"\bask\s+([A-Za-z][A-Za-z'’-]+)", re.I)
_HINT = re.compile(r"\bin\s+([A-Za-z][A-Za-z ]+)$")


def _injection(text: str) -> bool:
    lowered = text.lower()
    return any(phrase in lowered for phrase in _INJECTION)


def _rules(text: str) -> dict:
    if _injection(text):
        return {"intent": "other", "redirect_name": None, "redirect_hint": None}
    if _PAID.search(text):
        return {"intent": "paid", "redirect_name": None, "redirect_hint": None}
    asked = _ASK.search(text)
    if asked:
        hint_match = _HINT.search(text.strip())
        hint = hint_match.group(1).strip() if hint_match else None
        return {"intent": "redirect", "redirect_name": asked.group(1), "redirect_hint": hint}
    return {"intent": "other", "redirect_name": None, "redirect_hint": None}


def parse_reply(text: str, complete=None) -> dict:
    """The reply is data. A line that tries to instruct the model stays 'other'."""
    ruled = _rules(text or "")
    if _injection(text or "") or complete is None:
        return ruled
    try:
        parsed = complete("parse_reply", {"reply": text})
    except LLMUnavailable:
        return ruled
    if hasattr(parsed, "model_dump"):
        parsed = parsed.model_dump()
    if not isinstance(parsed, dict):
        return ruled
    intent = parsed.get("intent")
    if intent not in {"redirect", "paid", "other"}:
        return ruled
    return {
        "intent": intent,
        "redirect_name": parsed.get("redirect_name"),
        "redirect_hint": parsed.get("redirect_hint"),
    }
