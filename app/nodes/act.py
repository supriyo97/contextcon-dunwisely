"""Send the email, or stop for a person. Real people are not the recipients."""

from __future__ import annotations

import json
import uuid

from app.db import connect
from app.ledger import append
from app.mail import DailyCapReached, NotAllowlisted
from app.models import LedgerEntry, utcnow


def act(state: dict, mailer, db_path) -> dict:
    decision = state.get("decision") or {}
    case_id = state.get("case_id")
    draft = dict(state.get("draft") or {})
    trace = list(state.get("trace") or [])
    approved = state.get("approval") == "approve"
    reply_needs_person = state.get("reply_intent") == "other"
    if (decision.get("needs_human") and not approved) or (reply_needs_person and not approved):
        _store(
            db_path,
            case_id,
            kind="approval_request",
            status="awaiting_approval",
            draft=draft,
            to_email=None,
            blocked=None,
            case_status="needs_human",
        )
        trace.append("act:approval")
        return {"trace": trace, "draft": draft}
    extra = [item for item in (state.get("allowlist") or []) if item]
    to_email = extra[0] if extra else mailer.recipient()
    draft["to_email"] = to_email
    try:
        sent = mailer.send(case_id, to_email, draft.get("subject") or "", draft.get("rendered") or "", extra=extra)
    except NotAllowlisted:
        _store(db_path, case_id, kind="email", status="blocked", draft=draft, to_email=to_email, blocked="not_allowlisted")
        trace.append("act:blocked")
        return {"trace": trace, "draft": draft}
    except DailyCapReached:
        _store(db_path, case_id, kind="email", status="blocked", draft=draft, to_email=to_email, blocked="daily_cap")
        trace.append("act:blocked")
        return {"trace": trace, "draft": draft}
    draft["message_id"] = sent["message_id"]
    _store(
        db_path,
        case_id,
        kind="email",
        status="sent",
        draft=draft,
        to_email=to_email,
        blocked=None,
        thread_id=sent.get("thread_id"),
        case_status="waiting",
    )
    trace.append("act:sent")
    return {"trace": trace, "draft": draft}


def _store(db_path, case_id, *, kind, status, draft, to_email, blocked, thread_id=None, case_status=None) -> None:
    if not case_id or db_path is None:
        return
    conn = connect(db_path)
    try:
        conn.execute(
            """
            INSERT INTO actions (
                action_id, case_id, kind, intended_for, to_email, subject, body, thread_id, status, blocked_reason
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                f"act-{uuid.uuid4().hex[:8]}",
                case_id,
                kind,
                draft.get("intended_for"),
                to_email,
                draft.get("subject"),
                draft.get("body"),
                thread_id,
                status,
                blocked,
            ),
        )
        if status == "sent":
            message_id = draft.get("message_id") or f"msg-{uuid.uuid4().hex[:8]}"
            if conn.execute("SELECT 1 FROM messages WHERE message_id = ?", (message_id,)).fetchone():
                message_id = f"msg-{uuid.uuid4().hex[:12]}"
            conn.execute(
                """
                INSERT INTO messages (
                    message_id, case_id, direction, from_addr, to_email, subject, body, thread_id, at
                ) VALUES (?, ?, 'out', ?, ?, ?, ?, ?, ?)
                """,
                (
                    message_id,
                    case_id,
                    "ledgerline@localhost",
                    to_email,
                    draft.get("subject"),
                    draft.get("rendered"),
                    thread_id,
                    utcnow(),
                ),
            )
        if case_status:
            conn.execute(
                "UPDATE cases SET status = ?, updated_at = ? WHERE case_id = ?",
                (case_status, utcnow(), case_id),
            )
        conn.commit()
        append(
            conn,
            LedgerEntry(
                entry_id=f"{case_id}-act-{uuid.uuid4().hex[:8]}",
                case_id=case_id,
                at=utcnow(),
                node="act",
                summary="The email was sent." if status == "sent" else "A person has to approve before any email.",
                detail={"status": status, "blocked_reason": blocked},
            ),
        )
    finally:
        conn.close()
