"""Customer file built from saved responses. Names are not asserted."""

import pytest

from app.config import ROOT
from seed.build_seed import customer_records, pick_contact, title_rank, write_customers


def test_title_rank_follows_the_policy_order() -> None:
    assert title_rank("Chief Financial Officer") < title_rank("VP, Finance")
    assert title_rank("VP, Finance") < title_rank("Controller")
    assert title_rank("Controller") < title_rank("Finance Manager")
    assert title_rank("Finance Manager") < title_rank("Accounts Payable Specialist")
    assert title_rank("Accounts Payable Specialist") < title_rank("Violin Teacher")


def test_pick_contact_keeps_a_leaver_and_a_current_owner_apart() -> None:
    left = {
        "crustdata_person_id": 1,
        "basic_profile": {"name": "Pat Example"},
        "experience": {"employment_details": {
            "current": [{"name": "Other Co", "company_website": "https://other.example"}],
            "past": [{"name": "Retool", "title": "Chief Financial Officer", "company_website": "https://retool.com"}],
        }},
    }
    stayed = {
        "crustdata_person_id": 2,
        "basic_profile": {"name": "Sam Example"},
        "experience": {"employment_details": {
            "current": [{"name": "Retool", "title": "Controller", "company_website": "https://retool.com"}],
            "past": [],
        }},
    }
    leaver = pick_contact([left, stayed], "retool.com", "Retool", left=True)
    owner = pick_contact([left, stayed], "retool.com", "Retool", left=False)
    assert leaver is not None and owner is not None
    assert leaver["contact_person_ref"] == "1"
    assert leaver["contact_title"] == "Chief Financial Officer"
    assert owner["contact_person_ref"] == "2"
    assert owner["contact_title"] == "Controller"


def test_short_link_still_counts_as_the_company() -> None:
    person = {
        "crustdata_person_id": 9,
        "basic_profile": {"name": "Jo Example"},
        "experience": {"employment_details": {
            "current": [{"name": "Webflow", "title": "VP, Finance", "company_website": "https://wfl.io/li"}],
            "past": [],
        }},
    }
    chosen = pick_contact([person], "webflow.com", "Webflow", left=False)
    assert chosen is not None
    assert chosen["contact_title"] == "VP, Finance"


@pytest.mark.skipif(not (ROOT / "saved" / "cache").is_dir(), reason="saved responses stay on this machine")
def test_approved_customers_match_the_report() -> None:
    records = customer_records()
    assert [row["expected_case_type"] for row in records] == [
        "CONTACT_LEFT", "CONTACT_LEFT", "CONTACT_LEFT",
        "CARD_ISSUE", "CARD_ISSUE",
        "DISTRESS", "DISTRESS",
        "DEAD", "ACQUIRED", "UNVERIFIABLE",
    ]
    assert records[0]["mrr_cents"] == 240000
    assert records[0]["company_domain"] == "retool.com"
    assert records[-1]["company_domain"] == ""
    assert records[-1]["contact_name"] is None
    assert records[-2]["expected_case_type"] == "ACQUIRED"
    dead = next(row for row in records if row["expected_case_type"] == "DEAD")
    assert dead["contact_name"] is None
    refs = {}
    for row in records:
        assert "email" not in row
        assert "@" not in json_blob(row)
        if row["contact_person_ref"]:
            refs.setdefault(row["company_domain"], set()).add(row["contact_person_ref"])
    assert len(refs["retool.com"]) == 2
    assert len(refs["webflow.com"]) == 2
    written = write_customers()
    assert written == ROOT / "saved" / "private" / "customers.json"
    assert written.is_file()


def json_blob(row: dict) -> str:
    return " ".join(str(value) for value in row.values() if not isinstance(value, (dict, list)))
