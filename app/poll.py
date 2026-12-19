"""Match a new reply to its case. Mail we sent ourselves is ignored."""

from __future__ import annotations

import re

from app.db import connect
from app.models import utcnow

TOKEN = re.compile(r"\[DW-(case-[A-Za-z0-9_-]+)\]")


def _own_message(message: dict) -> bool:
    sender = (message.get("from") or "").lower()
    if not sender or "ledgerline" in sender or sender.endswith("@localhost"):
        return True
    labels = message.get("labels") or []
    return "sent" in labels


def poll_once(mailer, *, client, db_path, customers, complete=None) -> int:
    from app.graph import continue_case

    handled = 0
    conn = connect(db_path)
    try:
        for message in mailer.poll():
            if _own_message(message):
                continue
            match = TOKEN.search(message.get("subject") or "")
            text = (message.get("text") or "").strip()
            message_id = message.get("message_id") or ""
            if not match or not text or not message_id:
                continue
            if conn.execute("SELECT 1 FROM messages WHERE message_id = ?", (message_id,)).fetchone():
                continue
            case_id = match.group(1)
            if conn.execute("SELECT 1 FROM cases WHERE case_id = ?", (case_id,)).fetchone() is None:
                continue
            conn.execute(
                """
                INSERT INTO messages (
                    message_id, case_id, direction, from_addr, to_email, subject, body, thread_id, at
                ) VALUES (?, ?, 'in', ?, '', ?, ?, ?, ?)
                """,
                (
                    message_id,
                    case_id,
                    message.get("from"),
                    message.get("subject"),
                    text,
                    message_id,
                    utcnow(),
                ),
            )
            conn.commit()
            continue_case(
                case_id[len("case-"):],
                {"reply": {"text": text, "message_id": message_id}},
                client=client,
                db_path=db_path,
                customers=customers,
                mailer=mailer,
                complete=complete,
            )
            handled += 1
    finally:
        conn.close()
    return handled
