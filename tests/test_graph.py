"""The case graph in saved mode. No network."""

import json
from pathlib import Path

import httpx
import pytest

from app.config import ROOT
from app.crustdata import Crustdata
from app.credits import Ledger
from app.graph import build_graph, load_customers, run_customer
from app.nodes.investigate import investigate
from langgraph.checkpoint.sqlite import SqliteSaver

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


@pytest.mark.skipif(not CUSTOMERS.is_file(), reason="the customer file stays on this machine")
def test_saved_run_does_not_open_a_connection(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*args, **kwargs):
        raise AssertionError("the graph opened a connection")

    monkeypatch.setattr(httpx, "Client", boom)
    result = run_customer("C01", client=_client(tmp_path), db_path=tmp_path / "case.db", customers=load_customers())
    assert result["decision"]["case_type"] == "CONTACT_LEFT"
    assert result["decision"]["rule_id"] == "R4"
    assert result["decision"]["needs_human"] is False


@pytest.mark.skipif(not CUSTOMERS.is_file(), reason="the customer file stays on this machine")
def test_every_customer_matches_and_survives_a_restart(tmp_path: Path) -> None:
    customers = load_customers()
    client = _client(tmp_path)
    db_path = tmp_path / "case.db"
    expected = {row["customer_id"]: row["expected_case_type"] for row in json.loads(CUSTOMERS.read_text())}
    humans = set()
    for customer_id, case_type in expected.items():
        result = run_customer(customer_id, client=client, db_path=db_path, customers=customers)
        assert result["decision"]["case_type"] == case_type, customer_id
        if result["decision"]["needs_human"]:
            humans.add(customer_id)
    assert humans == {"C06", "C08", "C10"}

    with SqliteSaver.from_conn_string(str(db_path)) as saver:
        graph = build_graph(saver, client, db_path, customers)
        snapshot = graph.get_state({"configurable": {"thread_id": "case-C01"}})
    assert snapshot.values["decision"]["case_type"] == "CONTACT_LEFT"
    assert snapshot.values["decision"]["reason"]


def test_a_call_that_does_not_fit_the_budget_is_not_made() -> None:
    class Live:
        mode = "live"

        def estimate(self, path, body):
            del path, body
            return 2.0

        def enrich_companies(self, **kwargs):
            raise AssertionError("enrich was called")

        def find_saved(self, *args, **kwargs):
            raise AssertionError("saved lookup was used")

        def person_search_body(self, domain, employment, limit):
            del domain, employment, limit
            return {}

    state = {
        "company_name": "Retool",
        "company_domain": "retool.com",
        "company": {"match_count": 1, "confidence": 1.0},
        "contact_person_ref": "1",
        "mrr_cents": 240000,
        "budget_left": 1.0,
        "credits_used": 0.0,
        "signals": [],
        "trace": [],
        "fresh": False,
    }
    result = investigate(state, Live())
    assert "budget:enrich" in result["trace"]
    assert "enrich" not in result["trace"]
