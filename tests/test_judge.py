"""Judge mode has no billing contact. It uses saved data and does not spend credits."""

from pathlib import Path

import pytest

from app.config import ROOT
from app.credits import Ledger
from app.crustdata import Crustdata
from app.graph import load_customers, run_customer
from app.judge import clean_domain, company_name_from_identify, customer_id_for, saved_company_name
from app.mail import FakeMailer

CUSTOMERS = ROOT / "saved" / "private" / "customers.json"


def _client(tmp_path: Path) -> Crustdata:
    client = Crustdata(
        mode="saved",
        ledger=Ledger(tmp_path / "ledger.jsonl", bucket_name="dev"),
        cache_dir=ROOT / "saved" / "cache",
        probe_dir=ROOT / "saved",
    )
    client.seed_probe()
    return client


def test_a_website_is_reduced_to_a_domain() -> None:
    assert clean_domain("https://www.Webflow.com/about") == "webflow.com"
    assert customer_id_for("webflow.com") == "J-webflow-com"


def test_a_live_judge_lookup_needs_exactly_one_company() -> None:
    one = [{
        "matched_on": "webflow.com",
        "matches": [{"company_data": {"basic_info": {"name": "Webflow"}}}],
    }]
    two = [{
        "matched_on": "apex.com",
        "matches": [
            {"company_data": {"basic_info": {"name": "Apex One"}}},
            {"company_data": {"basic_info": {"name": "Apex Two"}}},
        ],
    }]
    assert company_name_from_identify(one, "webflow.com") == "Webflow"
    assert company_name_from_identify(two, "apex.com") is None


@pytest.mark.skipif(not CUSTOMERS.is_file(), reason="the customer file stays on this machine")
def test_an_unknown_domain_is_not_looked_up_live(tmp_path: Path) -> None:
    assert saved_company_name(_client(tmp_path), "example.com") is None


@pytest.mark.skipif(not CUSTOMERS.is_file(), reason="the customer file stays on this machine")
def test_a_judge_case_emails_the_finance_role_without_a_contact(tmp_path: Path) -> None:
    client = _client(tmp_path)
    assert saved_company_name(client, "webflow.com") == "Webflow"
    mailer = FakeMailer()
    customers = load_customers()
    customers["J-webflow-com"] = {
        "customer_id": "J-webflow-com",
        "company_name": "Webflow",
        "company_domain": "webflow.com",
        "mrr_cents": 100000,
        "source": "judge",
        "allowlist": ["judge@ledgerline.test"],
    }
    result = run_customer(
        "J-webflow-com",
        client=client,
        db_path=tmp_path / "case.db",
        customers=customers,
        mailer=mailer,
    )
    assert result["decision"]["case_type"] == "CARD_ISSUE"
    assert result["decision"]["needs_human"] is False
    assert "no billing contact" in result["decision"]["reason"].lower()
    assert len(mailer.sent) == 1
    assert mailer.sent[0]["to"] == "judge@ledgerline.test"
    assert "no billing contact" in mailer.sent[0]["body"].lower()
    assert result["trace"].count("past-finance") == 0
