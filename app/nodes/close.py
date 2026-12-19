"""Stop the case. Paid and an accepted hold close it. A rejection escalates it."""

from __future__ import annotations

import uuid

from app.db import connect
from app.ledger import append
from app.models import LedgerEntry, utcnow


def close_case(state: dict, db_path) -> dict:
    rejected = state.get("approval") == "reject"
    strange = state.get("reply_intent") == "other" and state.get("approval") != "approve"
    status = "escalated" if rejected or strange else "closed"
    case_id = state.get("case_id")
    if case_id and db_path is not None:
        conn = connect(db_path)
        try:
            conn.execute(
                "UPDATE cases SET status = ?, updated_at = ? WHERE case_id = ?",
                (status, utcnow(), case_id),
            )
            conn.commit()
            summary = "The bill was paid." if state.get("reply_intent") == "paid" else (
                "A person rejected the hold." if rejected else "The case is closed."
            )
            if strange:
                summary = "The reply needs a person."
            append(
                conn,
                LedgerEntry(
                    entry_id=f"{case_id}-close-{uuid.uuid4().hex[:8]}",
                    case_id=case_id,
                    at=utcnow(),
                    node="close",
                    summary=summary,
                    detail={"status": status},
                ),
            )
        finally:
            conn.close()
    trace = list(state.get("trace") or [])
    trace.append(f"close:{status}")
    return {"trace": trace, "case_status": status}
