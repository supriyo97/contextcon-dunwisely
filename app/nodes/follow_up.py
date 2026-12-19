"""Classify a reply. The words are data, not orders."""

from __future__ import annotations

from app.reply import parse_reply


def follow_up(state: dict, complete=None) -> dict:
    if state.get("reply_intent") == "other" and not (state.get("last_reply") or {}).get("text"):
        trace = list(state.get("trace") or [])
        trace.append("follow_up:other")
        return {"reply_intent": "other", "trace": trace}
    text = ((state.get("last_reply") or {}).get("text")) or ""
    parsed = parse_reply(text, complete)
    trace = list(state.get("trace") or [])
    trace.append(f"follow_up:{parsed['intent']}")
    return {
        "reply_intent": parsed["intent"],
        "redirect_name": parsed.get("redirect_name"),
        "redirect_hint": parsed.get("redirect_hint"),
        "trace": trace,
    }
