"""One case, one thread. The checkpoint id is the case id."""

from __future__ import annotations

import json
import os
from typing import TypedDict

# Read at import by the checkpoint serializer. Must be set before langgraph loads.
os.environ.setdefault("LANGGRAPH_STRICT_MSGPACK", "true")

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.errors import GraphInterrupt
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command


class CaseState(TypedDict, total=False):
    case_id: str
    customer_id: str
    company_name: str
    company_domain: str
    contact_person_ref: str | None
    source: str
    allowlist: list
    mrr_cents: int
    fresh: bool
    company: dict
    signals: list
    budget_left: float
    credits_used: float
    tremor: dict | None
    decision: dict
    draft: dict
    last_reply: dict
    reply_intent: str
    redirect_name: str
    redirect_hint: str
    approval: str
    trace: list

from app.config import ROOT
from app.crustdata import Crustdata
from app.mail import FakeMailer
from app.nodes.act import act
from app.nodes.close import close_case
from app.nodes.decide import decide
from app.nodes.follow_up import follow_up
from app.nodes.forecast import forecast
from app.nodes.ingest import ingest
from app.nodes.investigate import investigate
from app.nodes.resolve import resolve
from app.nodes.wait import wait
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

    def wait_node(state: dict) -> dict:
        return wait(state)

    def follow_node(state: dict) -> dict:
        return follow_up(state, complete)

    def close_node(state: dict) -> dict:
        return close_case(state, db_path)

    def after_decide(state: dict) -> str:
        decision = state.get("decision") or {}
        if decision.get("needs_human") and decision.get("case_type") == "DISTRESS":
            return "write"
        if decision.get("needs_human"):
            return "hold"
        return "write"

    def after_wait(state: dict) -> str:
        if state.get("approval") == "reject":
            return "close"
        if state.get("approval") == "approve":
            reply = ((state.get("last_reply") or {}).get("text")) or ""
            if (state.get("decision") or {}).get("case_type") == "DISTRESS" and not reply:
                return "write"
            return "close"
        return "follow_up"

    def after_follow(state: dict) -> str:
        if state.get("reply_intent") == "paid":
            return "close"
        if state.get("reply_intent") == "redirect":
            return "write"
        return "hold"

    graph = StateGraph(CaseState)
    graph.add_node("ingest", ingest_node)
    graph.add_node("resolve", resolve_node)
    graph.add_node("investigate", investigate_node)
    graph.add_node("forecast", forecast_node)
    graph.add_node("decide", decide_node)
    graph.add_node("write", write_node)
    graph.add_node("act", act_node)
    graph.add_node("wait", wait_node)
    graph.add_node("follow_up", follow_node)
    graph.add_node("close", close_node)
    graph.add_edge(START, "ingest")
    graph.add_edge("ingest", "resolve")
    graph.add_edge("resolve", "investigate")
    graph.add_edge("investigate", "forecast")
    graph.add_edge("forecast", "decide")
    graph.add_conditional_edges("decide", after_decide, {"write": "write", "hold": "act"})
    graph.add_edge("write", "act")
    graph.add_edge("act", "wait")
    graph.add_conditional_edges("wait", after_wait, {"follow_up": "follow_up", "write": "write", "close": "close"})
    graph.add_conditional_edges("follow_up", after_follow, {"write": "write", "close": "close", "hold": "act"})
    graph.add_edge("close", END)
    return graph.compile(checkpointer=checkpointer)


def run_customer(customer_id: str, *, client: Crustdata, db_path, customers: dict[str, dict], mailer=None, complete=None, vendor: str = "Ledgerline (demo vendor)", fresh: bool = False):
    case_id = f"case-{customer_id}"
    config = {"configurable": {"thread_id": case_id}}
    with SqliteSaver.from_conn_string(str(db_path)) as saver:
        graph = build_graph(saver, client, db_path, customers, mailer=mailer, complete=complete, vendor=vendor)
        try:
            result = graph.invoke({"customer_id": customer_id, "fresh": fresh}, config)
        except GraphInterrupt:
            result = graph.get_state(config).values
    return result


def apply_case_action(values: dict, payload: dict, *, mailer, db_path, vendor: str = "Ledgerline (demo vendor)", complete=None) -> dict:
    """Used when a case was saved before the wait node existed."""
    if payload.get("approval") == "reject":
        values = {**values, "approval": "reject"}
        return {**values, **close_case(values, db_path)}
    if payload.get("approval") == "approve":
        values = {**values, "approval": "approve"}
        reply = ((values.get("last_reply") or {}).get("text")) or ""
        if (values.get("decision") or {}).get("case_type") == "DISTRESS" and not reply:
            values.update(write(values, vendor, None))
            values.update(act(values, mailer, db_path))
            return values
        return {**values, **close_case(values, db_path)}
    if payload.get("reply"):
        values = {**values, "last_reply": payload["reply"]}
        values.update(follow_up(values, complete))
        if values.get("reply_intent") == "redirect":
            values.update(write(values, vendor, None))
            values.update(act(values, mailer, db_path))
            return values
        if values.get("reply_intent") == "paid":
            return {**values, **close_case(values, db_path)}
        values.update(act(values, mailer, db_path))
        return values
    if payload.get("timeout"):
        values = {**values, "reply_intent": "other", "last_reply": {"text": ""}}
        return {**values, **close_case(values, db_path)}
    return values


def continue_case(customer_id: str, payload: dict, *, client: Crustdata, db_path, customers: dict[str, dict], mailer=None, complete=None, vendor: str = "Ledgerline (demo vendor)"):
    resumed = resume_case(
        customer_id,
        payload,
        client=client,
        db_path=db_path,
        customers=customers,
        mailer=mailer,
        complete=complete,
        vendor=vendor,
    )
    if resumed is not None:
        return resumed
    case_id = f"case-{customer_id}"
    config = {"configurable": {"thread_id": case_id}}
    with SqliteSaver.from_conn_string(str(db_path)) as saver:
        graph = build_graph(saver, client, db_path, customers, mailer=mailer, complete=complete, vendor=vendor)
        values = dict(graph.get_state(config).values or {})
    if not values.get("decision"):
        return None
    return apply_case_action(values, payload, mailer=mailer, db_path=db_path, vendor=vendor, complete=complete)


def resume_case(customer_id: str, payload: dict, *, client: Crustdata, db_path, customers: dict[str, dict], mailer=None, complete=None, vendor: str = "Ledgerline (demo vendor)"):
    """Continue a case that is sitting at the wait. Returns None if it is not waiting."""
    case_id = f"case-{customer_id}"
    config = {"configurable": {"thread_id": case_id}}
    with SqliteSaver.from_conn_string(str(db_path)) as saver:
        graph = build_graph(saver, client, db_path, customers, mailer=mailer, complete=complete, vendor=vendor)
        if not graph.get_state(config).next:
            return None
        try:
            return graph.invoke(Command(resume=payload), config)
        except GraphInterrupt:
            return graph.get_state(config).values


def case_trace(customer_id: str, *, db_path, customers: dict[str, dict]) -> list[str]:
    """The steps already stored for this case. Does not run the case again."""
    from app.crustdata import get_client

    client = get_client()
    try:
        config = {"configurable": {"thread_id": f"case-{customer_id}"}}
        with SqliteSaver.from_conn_string(str(db_path)) as saver:
            graph = build_graph(saver, client, db_path, customers)
            values = graph.get_state(config).values or {}
        return list(values.get("trace") or [])
    finally:
        client.close()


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
