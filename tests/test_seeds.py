"""Every approved customer, decided from saved responses, lands on the type we kept."""

import json

import pytest

from app.config import ROOT
from app.models import load_policy
from app.rules import decide
from seed.build_seed import evidence_for

CUSTOMERS = ROOT / "saved" / "private" / "customers.json"


@pytest.mark.skipif(not CUSTOMERS.is_file(), reason="the customer file stays on this machine")
def test_every_approved_customer_matches_its_expected_type() -> None:
    policy = load_policy()
    rows = json.loads(CUSTOMERS.read_text())
    assert len(rows) == 10
    humans = set()
    for row in rows:
        signals, company = evidence_for(row)
        decision = decide(signals, company, None, row, policy)
        assert decision.case_type == row["expected_case_type"], row["customer_id"]
        if decision.needs_human:
            humans.add(row["customer_id"])
    assert humans == {"C06", "C08", "C10"}
