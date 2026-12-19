"""Apply the rules and store the decision on the case."""

from __future__ import annotations

import json
import sqlite3
import uuid

from app.db import connect
from app.ledger import append
from app.models import LedgerEntry, load_policy, utcnow
from app.rules import decide as apply_rules


def decide(state: dict, db_path) -> dict:
    policy = load_policy()
    decision = apply_rules(
        list(state.get("signals") or []),
        dict(state.get("company") or {}),
        state.get("tremor"),
        {"mrr_cents": int(state.get("mrr_cents") or 0)},
        policy,
    )
    payload = {
        "case_type": decision.case_type,
        "rule_id": decision.rule_id,
        "reason": decision.reason,
        "signal_ids": list(decision.signal_ids),
        "needs_human": decision.needs_human,
        "policy_version": decision.policy_version,
    }
    case_id = state.get("case_id")
    if case_id and db_path is not None:
        status = "needs_human" if decision.needs_human else "running"
        conn = connect(db_path)
        try:
            conn.execute(
                """
                UPDATE cases
                SET decision_json = ?, status = ?, credits_used = ?, updated_at = ?
                WHERE case_id = ?
                """,
                (json.dumps(payload), status, float(state.get("credits_used") or 0), utcnow(), case_id),
            )
            conn.commit()
            append(
                conn,
                LedgerEntry(
                    entry_id=f"{case_id}-decide-{uuid.uuid4().hex[:8]}",
                    case_id=case_id,
                    at=utcnow(),
                    node="decide",
                    summary=decision.reason,
                    detail={"rule_id": decision.rule_id, "case_type": decision.case_type},
                ),
            )
        finally:
            conn.close()
    return {"decision": payload}
