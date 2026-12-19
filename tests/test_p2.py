import sqlite3
from pathlib import Path

import pytest

from app.db import connect, count_rows, insert_customer, insert_event, open_case, record_credit, reset_demo
from app.ledger import append
from app.models import CreditEntry, Customer, LedgerEntry, PaymentFailedEvent, case_budget, load_policy, utcnow


def _customer(mrr_cents: int = 240_000) -> Customer:
    return Customer(
        customer_id="C01",
        company_name="Retool",
        company_domain="retool.com",
        mrr_cents=mrr_cents,
        source="seed",
        expected_case_type="CARD_ISSUE",
    )


def _event(amount_cents: int = 4900) -> PaymentFailedEvent:
    return PaymentFailedEvent(
        event_id="evt-1",
        customer_id="C01",
        amount_cents=amount_cents,
        decline_code="card_declined",
        occurred_at="2026-12-19T07:30:00+00:00",
        source="billing",
        fresh=False,
    )


def test_event_insert_is_idempotent(tmp_path: Path) -> None:
    conn = connect(tmp_path / "dunwisely.db")
    insert_customer(conn, _customer())
    first = insert_event(conn, _event(4900))
    second = insert_event(conn, _event(1))
    assert count_rows(conn, "events") == 1
    assert first.amount_cents == 4900
    assert second.amount_cents == 4900
    assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"


def test_ledger_refuses_update_and_delete(tmp_path: Path) -> None:
    conn = connect(tmp_path / "dunwisely.db")
    insert_customer(conn, _customer())
    insert_event(conn, _event())
    case = open_case(conn, "case-1", "evt-1")
    append(
        conn,
        LedgerEntry(
            entry_id="L1",
            case_id=case["case_id"],
            at=utcnow(),
            node="ingest",
            summary="Payment failed for 49.00.",
            detail={"credits": 0},
        ),
    )
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        conn.execute("UPDATE ledger SET summary = 'changed' WHERE entry_id = 'L1'")
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        conn.execute("DELETE FROM ledger WHERE entry_id = 'L1'")
    assert count_rows(conn, "ledger") == 1
    assert case["budget_credits"] == 14


def test_budget_matches_the_examples() -> None:
    policy = load_policy()
    assert case_budget(240_000, policy) == 14
    assert case_budget(80_000, policy) == 6
    assert case_budget(0, policy) == 3
    assert case_budget(10_000_000, policy) == 25


def test_demo_reset_keeps_customers_and_credits(tmp_path: Path) -> None:
    conn = connect(tmp_path / "dunwisely.db")
    insert_customer(conn, _customer())
    insert_event(conn, _event())
    case = open_case(conn, "case-1", "evt-1")
    append(
        conn,
        LedgerEntry("L1", case["case_id"], utcnow(), "ingest", "Opened.", {}),
    )
    record_credit(
        conn,
        CreditEntry(
            id="cr-1",
            at=utcnow(),
            endpoint="/company/identify",
            bucket="dev",
            estimated=0.2,
            actual=0.2,
            from_cache=False,
            request_hash="abc",
            case_id=case["case_id"],
        ),
    )
    conn.execute("CREATE TABLE checkpoints (thread_id TEXT)")
    conn.execute("INSERT INTO checkpoints (thread_id) VALUES ('case-1')")
    conn.commit()
    reset_demo(conn)
    assert count_rows(conn, "customers") == 1
    assert count_rows(conn, "credit_ledger") == 1
    assert count_rows(conn, "events") == 0
    assert count_rows(conn, "cases") == 0
    assert count_rows(conn, "ledger") == 0
    assert conn.execute("SELECT COUNT(*) FROM checkpoints").fetchone()[0] == 0


def test_event_without_a_customer_is_refused(tmp_path: Path) -> None:
    conn = connect(tmp_path / "dunwisely.db")
    with pytest.raises(sqlite3.IntegrityError):
        insert_event(conn, _event())
