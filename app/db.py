"""SQLite in WAL mode. The ledger table rejects UPDATE and DELETE."""

from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

from app.config import ROOT
from app.models import (
    CreditEntry,
    Customer,
    LedgerEntry,
    PaymentFailedEvent,
    case_budget,
    load_policy,
    priority,
    utcnow,
)

# LangGraph's SqliteSaver creates checkpoints and writes itself.
# Confirmed from the package source on 19 Dec 2026. We do not create them here.
CHECKPOINT_TABLES = ("checkpoints", "writes")

SCHEMA = """
CREATE TABLE IF NOT EXISTS customers (
    customer_id TEXT PRIMARY KEY,
    company_name TEXT NOT NULL,
    company_domain TEXT NOT NULL,
    crustdata_company_id TEXT,
    contact_name TEXT,
    contact_title TEXT,
    contact_person_ref TEXT,
    mrr_cents INTEGER NOT NULL,
    expected_case_type TEXT,
    source TEXT NOT NULL CHECK (source IN ('seed', 'judge')),
    allowlist_json TEXT NOT NULL DEFAULT '[]'
);

CREATE TABLE IF NOT EXISTS events (
    event_id TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL REFERENCES customers(customer_id),
    amount_cents INTEGER NOT NULL,
    decline_code TEXT NOT NULL,
    occurred_at TEXT NOT NULL,
    source TEXT NOT NULL CHECK (source IN ('billing', 'judge', 'seed')),
    fresh INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS cases (
    case_id TEXT PRIMARY KEY,
    event_id TEXT NOT NULL UNIQUE REFERENCES events(event_id),
    customer_id TEXT NOT NULL REFERENCES customers(customer_id),
    company_id TEXT,
    status TEXT NOT NULL CHECK (status IN ('running', 'waiting', 'needs_human', 'closed', 'escalated')),
    decision_json TEXT,
    tremor_json TEXT,
    budget_credits REAL NOT NULL,
    credits_used REAL NOT NULL DEFAULT 0,
    priority REAL NOT NULL,
    data_mode TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS signals (
    case_id TEXT NOT NULL REFERENCES cases(case_id),
    signal_id TEXT NOT NULL,
    field TEXT NOT NULL,
    value_json TEXT NOT NULL,
    source TEXT NOT NULL CHECK (source IN ('crustdata', 'web', 'billing', 'email', 'tremor')),
    source_ref TEXT NOT NULL,
    observed_at TEXT NOT NULL,
    credits REAL NOT NULL,
    is_personal INTEGER NOT NULL,
    PRIMARY KEY (case_id, signal_id)
);

CREATE TABLE IF NOT EXISTS actions (
    action_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL REFERENCES cases(case_id),
    kind TEXT NOT NULL CHECK (kind IN ('email', 'approval_request', 'stop_retries', 'offer_downgrade', 'escalate', 'watch_person')),
    intended_for TEXT,
    to_email TEXT,
    subject TEXT,
    body TEXT,
    thread_id TEXT,
    status TEXT NOT NULL CHECK (status IN ('planned', 'awaiting_approval', 'sent', 'blocked', 'failed')),
    blocked_reason TEXT
);

CREATE TABLE IF NOT EXISTS messages (
    message_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL REFERENCES cases(case_id),
    direction TEXT NOT NULL CHECK (direction IN ('in', 'out')),
    from_addr TEXT,
    to_email TEXT,
    subject TEXT,
    body TEXT,
    thread_id TEXT,
    at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ledger (
    entry_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL REFERENCES cases(case_id),
    at TEXT NOT NULL,
    node TEXT NOT NULL,
    summary TEXT NOT NULL,
    detail_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS credit_ledger (
    id TEXT PRIMARY KEY,
    at TEXT NOT NULL,
    endpoint TEXT NOT NULL,
    bucket TEXT NOT NULL,
    estimated REAL NOT NULL,
    actual REAL NOT NULL,
    case_id TEXT,
    from_cache INTEGER NOT NULL,
    request_hash TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS api_cache (
    request_hash TEXT PRIMARY KEY,
    endpoint TEXT NOT NULL,
    response_json TEXT NOT NULL,
    credits REAL,
    saved_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS llm_cache (
    request_hash TEXT PRIMARY KEY,
    task TEXT NOT NULL,
    response_json TEXT NOT NULL,
    model TEXT NOT NULL,
    saved_at TEXT NOT NULL
);

CREATE TRIGGER IF NOT EXISTS ledger_no_update
BEFORE UPDATE ON ledger
BEGIN
    SELECT RAISE(ABORT, 'ledger is append-only');
END;

CREATE TRIGGER IF NOT EXISTS ledger_no_delete
BEFORE DELETE ON ledger
BEGIN
    SELECT RAISE(ABORT, 'ledger is append-only');
END;
"""


def connect(path: Path | str) -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA journal_mode=WAL")
    conn.executescript(SCHEMA)
    return conn


def insert_customer(conn: sqlite3.Connection, customer: Customer) -> None:
    conn.execute(
        """
        INSERT INTO customers (
            customer_id, company_name, company_domain, crustdata_company_id,
            contact_name, contact_title, contact_person_ref, mrr_cents,
            expected_case_type, source, allowlist_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            customer.customer_id,
            customer.company_name,
            customer.company_domain,
            customer.crustdata_company_id,
            customer.contact_name,
            customer.contact_title,
            customer.contact_person_ref,
            customer.mrr_cents,
            customer.expected_case_type,
            customer.source,
            json.dumps(customer.allowlist),
        ),
    )
    conn.commit()


def insert_event(conn: sqlite3.Connection, event: PaymentFailedEvent) -> PaymentFailedEvent:
    """Insert once. A second call with the same event_id keeps the first row."""
    conn.execute(
        """
        INSERT INTO events (event_id, customer_id, amount_cents, decline_code, occurred_at, source, fresh)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(event_id) DO NOTHING
        """,
        (
            event.event_id,
            event.customer_id,
            event.amount_cents,
            event.decline_code,
            event.occurred_at,
            event.source,
            int(event.fresh),
        ),
    )
    conn.commit()
    return get_event(conn, event.event_id)


def get_event(conn: sqlite3.Connection, event_id: str) -> PaymentFailedEvent:
    row = conn.execute("SELECT * FROM events WHERE event_id = ?", (event_id,)).fetchone()
    if row is None:
        raise KeyError(event_id)
    return PaymentFailedEvent(
        event_id=row["event_id"],
        customer_id=row["customer_id"],
        amount_cents=row["amount_cents"],
        decline_code=row["decline_code"],
        occurred_at=row["occurred_at"],
        source=row["source"],
        fresh=bool(row["fresh"]),
    )


def open_case(
    conn: sqlite3.Connection,
    case_id: str,
    event_id: str,
    *,
    data_mode: str = "saved",
    p_distress: float | None = None,
    policy: dict | None = None,
) -> sqlite3.Row:
    """One case per event. The second call returns the case already opened."""
    existing = conn.execute("SELECT * FROM cases WHERE event_id = ?", (event_id,)).fetchone()
    if existing is not None:
        return existing
    event = get_event(conn, event_id)
    customer = conn.execute(
        "SELECT mrr_cents FROM customers WHERE customer_id = ?",
        (event.customer_id,),
    ).fetchone()
    if customer is None:
        raise KeyError(event.customer_id)
    chosen = policy if policy is not None else load_policy()
    now = utcnow()
    conn.execute(
        """
        INSERT INTO cases (
            case_id, event_id, customer_id, status, budget_credits, credits_used,
            priority, data_mode, created_at, updated_at
        ) VALUES (?, ?, ?, 'running', ?, 0, ?, ?, ?, ?)
        """,
        (
            case_id,
            event_id,
            event.customer_id,
            case_budget(customer["mrr_cents"], chosen),
            priority(customer["mrr_cents"], p_distress),
            data_mode,
            now,
            now,
        ),
    )
    conn.commit()
    row = conn.execute("SELECT * FROM cases WHERE case_id = ?", (case_id,)).fetchone()
    assert row is not None
    return row


def append_ledger(conn: sqlite3.Connection, entry: LedgerEntry) -> None:
    conn.execute(
        """
        INSERT INTO ledger (entry_id, case_id, at, node, summary, detail_json)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (entry.entry_id, entry.case_id, entry.at, entry.node, entry.summary, json.dumps(entry.detail)),
    )
    conn.commit()


def record_credit(conn: sqlite3.Connection, entry: CreditEntry) -> None:
    conn.execute(
        """
        INSERT INTO credit_ledger (
            id, at, endpoint, bucket, estimated, actual, case_id, from_cache, request_hash
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            entry.id,
            entry.at,
            entry.endpoint,
            entry.bucket,
            entry.estimated,
            entry.actual,
            entry.case_id,
            int(entry.from_cache),
            entry.request_hash,
        ),
    )
    conn.commit()


def reset_demo(conn: sqlite3.Connection) -> None:
    """Clear the run. Keep customers, both caches, and the credit ledger.

    The ledger trigger rejects DELETE. The wipe drops the table and creates it
    again, which is the one clear the demo is allowed to do.
    """
    conn.execute("DROP TABLE IF EXISTS ledger")
    for table in ("signals", "actions", "messages", "cases", "events"):
        conn.execute(f"DELETE FROM {table}")
    present = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    for name in CHECKPOINT_TABLES:
        if name in present:
            conn.execute(f"DELETE FROM {name}")
    conn.executescript(SCHEMA)


def count_rows(conn: sqlite3.Connection, table: str) -> int:
    allowed = {
        "customers", "events", "cases", "signals", "actions", "messages",
        "ledger", "credit_ledger", "api_cache", "llm_cache",
    }
    if table not in allowed:
        raise ValueError(f"Unknown table {table}.")
    return int(conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])


def main() -> None:
    if len(sys.argv) < 2 or sys.argv[1] != "demo":
        raise SystemExit("Usage: python -m app.db demo")
    from app.config import load_config

    cfg = load_config()
    path = Path(cfg["db_path"])
    if not path.is_absolute():
        path = ROOT / path
    conn = connect(path)
    reset_demo(conn)
    print(f"Cleared cases on {path.name}. Customers, caches, and the credit ledger stay.")


if __name__ == "__main__":
    main()
