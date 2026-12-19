import json
from pathlib import Path

import httpx
import pytest

from app.config import ROOT
from app.crustdata import Crustdata
from app.credits import Ledger
from seed.build_seed import (
    SeedCap,
    classify_saved,
    company_facts,
    live_labels,
    load_candidates,
    person_at,
    person_left,
    plan,
    require_under_cap,
    total,
)


def _client(tmp_path: Path, probe: Path | None = None) -> Crustdata:
    return Crustdata(
        mode="saved",
        ledger=Ledger(tmp_path / "ledger.jsonl", bucket_name="seed"),
        cache_dir=tmp_path / "cache",
        probe_dir=probe or tmp_path / "probe",
    )


def test_plan_does_not_open_a_connection(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*args, **kwargs):
        raise AssertionError("the plan called the network")

    monkeypatch.setattr(httpx, "Client", boom)
    rows = plan(load_candidates(), _client(tmp_path, ROOT / "saved"))
    assert total(rows) < 400
    assert total(rows, when="now") < total(rows)
    retool = [row for row in rows if row["kind"] == "identify" and row["label"] == "retool.com"]
    assert retool[0]["cached"] is True
    assert retool[0]["estimate"] == 0
    assert "retool.com" not in live_labels(rows, "identify")
    assert "webflow.com" in live_labels(rows, "enrich")


def test_a_new_company_is_priced_before_anyone_is_fetched(tmp_path: Path) -> None:
    client = _client(tmp_path)
    rows = plan(
        [
            {
                "name": "Example",
                "domain": "example.com",
                "expected": "CONTACT_LEFT",
                "mrr_usd": 2400,
                "role": "primary",
            }
        ],
        client,
    )
    by_kind = {row["kind"]: row["estimate"] for row in rows}
    assert by_kind["identify"] == 0.2
    assert by_kind["enrich"] == 2
    assert by_kind["person_search_past"] == pytest.approx(2.3)
    assert by_kind["person_enrich"] == 1
    assert by_kind["person_search_current"] == pytest.approx(1.15)


def test_plan_over_the_cap_makes_no_calls(tmp_path: Path) -> None:
    rows = [{"estimate": 401, "when": "now", "cached": False}]
    with pytest.raises(SeedCap):
        require_under_cap(rows, cap=400)


def test_saved_companies_match_their_expected_type() -> None:
    enrich = json.loads((ROOT / "saved" / "company_enrich.json").read_text())["body"]
    by_domain = {item["matched_on"]: company_facts(item) for item in enrich}
    linear = by_domain["linear.app"]
    assert classify_saved("DISTRESS", matches=linear["matches"], status=linear["status"], growth=linear["growth"], acquired=linear["acquired"], leaver=None, finance_owner=None) == "DISTRESS"
    retool = by_domain["retool.com"]
    assert retool["growth"] > -0.15
    assert retool["status"] == "active"

    past = json.loads((ROOT / "saved" / "private" / "person_search_past.json").read_text())["body"]["profiles"]
    current = json.loads((ROOT / "saved" / "private" / "person_search_current.json").read_text())["body"]["profiles"]
    assert any(person_left(profile, "retool.com") for profile in past)
    assert any(person_at(profile, "retool.com") for profile in current)
    assert classify_saved(
        "CONTACT_LEFT",
        matches=1,
        status="active",
        growth=retool["growth"],
        acquired=False,
        leaver=True,
        finance_owner=True,
    ) == "CONTACT_LEFT"
    assert classify_saved(
        "CARD_ISSUE",
        matches=1,
        status="active",
        growth=retool["growth"],
        acquired=False,
        leaver=False,
        finance_owner=True,
    ) == "CARD_ISSUE"

    apex = json.loads((ROOT / "saved" / "company_identify_apex.json").read_text())["body"][0]
    assert classify_saved("UNVERIFIABLE", matches=len(apex["matches"]), status=None, growth=None, acquired=False, leaver=None, finance_owner=None) == "UNVERIFIABLE"
