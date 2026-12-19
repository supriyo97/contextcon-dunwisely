"""Open one case for a failed payment. A second run keeps the first case."""

from __future__ import annotations

import sqlite3
import uuid

from app.db import connect, insert_customer, insert_event, open_case
from app.ledger import append
from app.models import Customer, LedgerEntry, PaymentFailedEvent, utcnow


def ensure_customer(conn: sqlite3.Connection, row: dict) -> None:
    found = conn.execute(
        "SELECT 1 FROM customers WHERE customer_id = ?",
        (row["customer_id"],),
    ).fetchone()
    if found is not None:
        return
    insert_customer(
        conn,
        Customer(
            customer_id=row["customer_id"],
            company_name=row["company_name"],
            company_domain=row["company_domain"],
            mrr_cents=int(row["mrr_cents"]),
            source=row.get("source") or "seed",
            crustdata_company_id=row.get("crustdata_company_id"),
            contact_name=row.get("contact_name"),
            contact_title=row.get("contact_title"),
            contact_person_ref=row.get("contact_person_ref"),
            expected_case_type=row.get("expected_case_type"),
            allowlist=list(row.get("allowlist") or []),
        ),
    )


def ingest(state: dict, row: dict, db_path) -> dict:
    case_id = state.get("case_id") or f"case-{row['customer_id']}"
    event_id = f"evt-{row['customer_id']}"
    conn = connect(db_path)
    try:
        ensure_customer(conn, row)
        insert_event(
            conn,
            PaymentFailedEvent(
                event_id=event_id,
                customer_id=row["customer_id"],
                amount_cents=int(row["mrr_cents"]),
                decline_code="card_declined",
                occurred_at=utcnow(),
                source=row.get("source") if row.get("source") in {"billing", "judge", "seed"} else "seed",
                fresh=bool(state.get("fresh")),
            ),
        )
        opened = open_case(conn, case_id, event_id, data_mode="saved")
        append(
            conn,
            LedgerEntry(
                entry_id=f"{case_id}-ingest-{uuid.uuid4().hex[:8]}",
                case_id=case_id,
                at=utcnow(),
                node="ingest",
                summary="A payment failed. The case is open.",
                detail={"event_id": event_id},
            ),
        )
    finally:
        conn.close()
    return {
        "case_id": case_id,
        "customer_id": row["customer_id"],
        "company_name": row["company_name"],
        "company_domain": row["company_domain"],
        "contact_person_ref": row.get("contact_person_ref"),
        "source": row.get("source") or "seed",
        "allowlist": list(row.get("allowlist") or []),
        "mrr_cents": int(row["mrr_cents"]),
        "fresh": bool(state.get("fresh")),
        "company": {},
        "signals": [],
        "budget_left": float(opened["budget_credits"]),
        "credits_used": 0.0,
        "trace": ["ingest"],
    }
