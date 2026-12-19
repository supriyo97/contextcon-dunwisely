"""Pause until a reply or an approval arrives. The process can restart."""

from __future__ import annotations

from langgraph.types import interrupt


def wait(state: dict) -> dict:
    decision = state.get("decision") or {}
    waiting_for = "approval" if decision.get("needs_human") and not state.get("approval") else "reply"
    if state.get("reply_intent") == "other":
        waiting_for = "approval"
    answer = interrupt({"waiting_for": waiting_for, "case_id": state.get("case_id")})
    trace = list(state.get("trace") or [])
    if not isinstance(answer, dict):
        answer = {"reply": {"text": str(answer)}}
    if answer.get("timeout"):
        trace.append("wait:timeout")
        return {"reply_intent": "other", "trace": trace, "last_reply": {"text": ""}}
    if answer.get("approval"):
        trace.append("wait:approval")
        return {"approval": answer["approval"], "trace": trace}
    trace.append("wait:reply")
    return {"last_reply": answer.get("reply") or {"text": ""}, "trace": trace}
