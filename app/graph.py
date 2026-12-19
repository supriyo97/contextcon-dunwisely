"""One case, one thread. The checkpoint id is the case id."""

from __future__ import annotations

import json
import os
from typing import TypedDict

# Read at import by the checkpoint serializer. Must be set before langgraph loads.
os.environ.setdefault("LANGGRAPH_STRICT_MSGPACK", "true")

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph


class CaseState(TypedDict, total=False):
    case_id: str
    customer_id: str
    company_name: str
    company_domain: str
    contact_person_ref: str | None
    mrr_cents: int
    fresh: bool
    company: dict
    signals: list
    budget_left: float
    credits_used: float
    tremor: dict | None
    decision: dict
    draft: dict
    trace: list

from app.config import ROOT
from app.crustdata import Crustdata
from app.mail import FakeMailer
from app.nodes.act import act
from app.nodes.decide import decide
from app.nodes.forecast import forecast
from app.nodes.ingest import ingest
from app.nodes.investigate import investigate
from app.nodes.resolve import resolve
from app.nodes.write import write

CUSTOMERS = ROOT / "saved" / "private" / "customers.json"


def load_customers(path=CUSTOMERS) -> dict[str, dict]:
    if not path.is_file():
        raise SystemExit(f"Missing {path}. Run: .venv/bin/python -m seed.build_seed --customers")
    rows = json.loads(path.read_text())
    return {row["customer_id"]: row for row in rows}


def build_graph(checkpointer, client: Crustdata, db_path, customers: dict[str, dict], mailer=None, complete=None, vendor: str = "Ledgerline (demo vendor)"):
    mailer = mailer or FakeMailer()
    def ingest_node(state: dict) -> dict:
        row = customers.get(state.get("customer_id"))
        if row is None:
            raise SystemExit(f"No customer {state.get('customer_id')}.")
        return ingest(state, row, db_path)

    def resolve_node(state: dict) -> dict:
        return resolve(state, client)

    def investigate_node(state: dict) -> dict:
        return investigate(state, client)

    def forecast_node(state: dict) -> dict:
        return forecast(state)

    def decide_node(state: dict) -> dict:
        return decide(state, db_path)

    def write_node(state: dict) -> dict:
        return write(state, vendor, complete)

    def act_node(state: dict) -> dict:
        return act(state, mailer, db_path)

    def after_decide(state: dict) -> str:
        if (state.get("decision") or {}).get("needs_human"):
            return "hold"
        return "write"

    graph = StateGraph(CaseState)
    graph.add_node("ingest", ingest_node)
    graph.add_node("resolve", resolve_node)
    graph.add_node("investigate", investigate_node)
    graph.add_node("forecast", forecast_node)
    graph.add_node("decide", decide_node)
    graph.add_node("write", write_node)
    graph.add_node("act", act_node)
    graph.add_edge(START, "ingest")
    graph.add_edge("ingest", "resolve")
    graph.add_edge("resolve", "investigate")
    graph.add_edge("investigate", "forecast")
    graph.add_edge("forecast", "decide")
    graph.add_conditional_edges("decide", after_decide, {"write": "write", "hold": "act"})
    graph.add_edge("write", "act")
    graph.add_edge("act", END)
    return graph.compile(checkpointer=checkpointer)


def run_customer(customer_id: str, *, client: Crustdata, db_path, customers: dict[str, dict], mailer=None, complete=None, vendor: str = "Ledgerline (demo vendor)"):
    case_id = f"case-{customer_id}"
    config = {"configurable": {"thread_id": case_id}}
    with SqliteSaver.from_conn_string(str(db_path)) as saver:
        graph = build_graph(saver, client, db_path, customers, mailer=mailer, complete=complete, vendor=vendor)
        result = graph.invoke({"customer_id": customer_id, "fresh": False}, config)
    return result


def format_result(result: dict) -> str:
    decision = result.get("decision") or {}
    lines = [
        f"{result.get('customer_id')} {result.get('company_name')}",
        f"{decision.get('rule_id')} {decision.get('case_type')}",
        decision.get("reason") or "",
        f"a person must approve: {'yes' if decision.get('needs_human') else 'no'}",
        "evidence:",
    ]
    for signal in result.get("signals") or []:
        lines.append(f"  {signal['field']}: {signal['value']}")
    if not result.get("signals"):
        lines.append(f"  company matches: {(result.get('company') or {}).get('match_count')}")
    draft = result.get("draft") or {}
    if draft:
        lines.append(f"email: {draft.get('source')} to {draft.get('to_email') or 'not sent'}")
        rendered = draft.get("rendered") or ""
        if "moved on" in rendered or draft.get("source"):
            lines.append(rendered)
    lines.append("steps: " + ", ".join(result.get("trace") or []))
    return "\n".join(lines)
