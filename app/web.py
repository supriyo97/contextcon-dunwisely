"""The console. It reads the case database and does not print contact names."""

from __future__ import annotations

import json
import os
import threading
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.config import ROOT, load_config
from app.credits import Ledger
from app.db import connect

IST = timezone(timedelta(hours=5, minutes=30))

CASE_LABELS = {
    "CONTACT_LEFT": ("Contact left", "info"),
    "CARD_ISSUE": ("Card issue", "success"),
    "DISTRESS": ("Shrinking", "warning"),
    "DEAD": ("Shut down", "danger"),
    "ACQUIRED": ("Acquired", "warning"),
    "UNVERIFIABLE": ("Unclear", "danger"),
}
STATUS_LABELS = {
    "running": ("Running", "info"),
    "waiting": ("Waiting", "info"),
    "needs_human": ("Needs a person", "danger"),
    "closed": ("Closed", "success"),
    "escalated": ("Escalated", "warning"),
}

def _poll_loop(stop: threading.Event) -> None:
    from app.crustdata import get_client
    from app.graph import load_customers
    from app.mail import open_mailer
    from app.poll import poll_once

    while not stop.wait(5):
        client = None
        try:
            client = get_client()
            poll_once(open_mailer(), client=client, db_path=_db(), customers=load_customers())
        except Exception:
            pass
        finally:
            if client is not None:
                client.close()


@asynccontextmanager
async def _lifespan(app):
    del app
    stop = threading.Event()
    if os.environ.get("PYTEST_CURRENT_TEST"):
        yield
        return
    threading.Thread(target=_poll_loop, args=(stop,), daemon=True).start()
    yield
    stop.set()


app = FastAPI(lifespan=_lifespan)
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
templates = Jinja2Templates(directory=ROOT / "app" / "templates")


def _db() -> Path:
    cfg = load_config()
    path = Path(cfg["db_path"])
    return path if path.is_absolute() else ROOT / path


def _credits() -> tuple[str, str]:
    cfg = load_config()
    ledger = Ledger(ROOT / "saved" / "credit_ledger.jsonl", hard_cap=cfg["hard_cap"])
    report = ledger.report()
    return f"{report['core_total']:.2f}", f"{report['hard_cap']:.0f}"


def _common(page: str, title: str) -> dict:
    used, cap = _credits()
    return {
        "page": page,
        "title": title,
        "data_mode": load_config()["data_mode"].capitalize(),
        "credits_used": used,
        "credits_cap": cap,
    }


def _money(cents: int) -> str:
    return f"${cents / 100:,.0f}"


def _when(value: str) -> str:
    try:
        moment = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return value or ""
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(IST).strftime("%H:%M")


FACT_LABELS = {
    "company.match_count": "Companies matched",
    "company.confidence": "Match confidence",
    "company.status": "Company status",
    "company.growth_6m": "Headcount change, six months",
    "company.acquired": "Acquired",
    "company.name": "Company",
    "news.event": "News",
    "contact.left": "Billing contact has left",
    "finance_owner.present": "Someone in finance is still there",
    "finance_owner.title": "Finance role",
    "billing_contact.on_file": "Billing contact on file",
}


def _show(field: str, value) -> str:
    if isinstance(value, bool):
        return "yes" if value else "no"
    if field.endswith("growth_6m") and isinstance(value, (int, float)):
        return f"{value * 100:.1f}%"
    if isinstance(value, (str, int, float)):
        return str(value)
    return "recorded"


def _customers() -> list[dict]:
    path = ROOT / "saved" / "private" / "customers.json"
    if not path.is_file():
        return []
    rows = []
    for row in json.loads(path.read_text()):
        rows.append({
            "customer_id": row["customer_id"],
            "company_name": row["company_name"],
            "company_domain": row.get("company_domain") or "",
            "mrr_cents": int(row["mrr_cents"]),
        })
    seen = {row["customer_id"] for row in rows}
    path_db = _db()
    if path_db.is_file():
        conn = connect(path_db)
        try:
            for item in conn.execute(
                "SELECT customer_id, company_name, company_domain, mrr_cents FROM customers"
            ):
                if item[0] in seen:
                    continue
                rows.append({
                    "customer_id": item[0],
                    "company_name": item[1],
                    "company_domain": item[2] or "",
                    "mrr_cents": int(item[3]),
                })
        finally:
            conn.close()
    return rows


def _cases() -> dict[str, dict]:
    path = _db()
    if not path.is_file():
        return {}
    conn = connect(path)
    try:
        found = {}
        for row in conn.execute("SELECT case_id, customer_id, status, decision_json FROM cases"):
            decision = json.loads(row[3]) if row[3] else {}
            found[row[1]] = {
                "case_id": row[0],
                "status": row[2],
                "decision": decision,
            }
        return found
    finally:
        conn.close()


def _case_rows() -> list[dict]:
    cases = _cases()
    rows = []
    for customer in _customers():
        case = cases.get(customer["customer_id"]) or {}
        decision = case.get("decision") or {}
        case_type = decision.get("case_type")
        label, tone = CASE_LABELS.get(case_type, (case_type or "", "info"))
        status = case.get("status")
        status_label, status_tone = STATUS_LABELS.get(status, (status or "", "info"))
        needs_human = status == "needs_human"
        rows.append({
            **customer,
            "mrr": _money(customer["mrr_cents"]),
            "case_id": case.get("case_id"),
            "case_type": case_type,
            "case_label": label,
            "tone": tone,
            "status": status,
            "status_label": status_label,
            "status_tone": status_tone,
            "needs_human": needs_human,
            "human_label": "Yes" if needs_human else ("No" if case else ""),
        })
    rows.sort(key=lambda row: (not row["needs_human"], -row["mrr_cents"]))
    return rows


def _flow(customer_id: str, status: str, case_type: str, decision_label: str = "") -> tuple[list[str], list[dict], str]:
    from app.flow import describe, outcome, stages
    from app.graph import case_trace, load_customers

    trace = case_trace(customer_id, db_path=_db(), customers=load_customers())
    return (
        describe(trace, status=status, case_type=case_type),
        stages(trace, status=status, case_type=case_type, decision_label=decision_label),
        outcome(trace, status=status, case_type=case_type),
    )


def _snapshot(customer_id: str) -> dict:
    from langgraph.checkpoint.sqlite import SqliteSaver

    from app.crustdata import get_client
    from app.graph import build_graph, load_customers

    client = get_client()
    try:
        with SqliteSaver.from_conn_string(str(_db())) as saver:
            graph = build_graph(saver, client, _db(), load_customers())
            snapshot = graph.get_state({"configurable": {"thread_id": f"case-{customer_id}"}})
    finally:
        client.close()
    return dict(snapshot.values or {})


def _facts(customer_id: str) -> list[dict]:
    values = _snapshot(customer_id)
    facts = []
    seen = set()
    for signal in values.get("signals") or []:
        field = signal.get("field") or ""
        seen.add(field)
        facts.append({
            "label": FACT_LABELS.get(field, field),
            "field": field,
            "value": _show(field, signal.get("value")),
            "signal_id": signal.get("signal_id") or "",
        })
    company = values.get("company") or {}
    if "company.match_count" not in seen and company.get("match_count") is not None:
        facts.insert(0, {
            "label": FACT_LABELS["company.match_count"],
            "field": "company.match_count",
            "value": _show("company.match_count", company.get("match_count")),
            "signal_id": "S-matches",
        })
    if "company.confidence" not in seen and company.get("confidence") is not None:
        facts.insert(1 if facts else 0, {
            "label": FACT_LABELS["company.confidence"],
            "field": "company.confidence",
            "value": _show("company.confidence", company.get("confidence")),
            "signal_id": "S-confidence",
        })
    return facts


def _held_draft(customer_id: str) -> dict | None:
    from app.cite import strip_citations

    draft = _snapshot(customer_id).get("draft") or {}
    body = draft.get("rendered") or strip_citations(draft.get("body") or "")
    if not body:
        return None
    return {"subject": draft.get("subject") or "", "body": body}


def _writer():
    from app.llm import EmailDraft, LLMUnavailable, from_config

    llm = from_config(load_config())

    def complete(task, variables):
        if task != "write_email":
            raise LLMUnavailable("This step only writes the email.")
        return llm.complete_json(task, variables, EmailDraft)

    return complete


@app.exception_handler(StarletteHTTPException)
async def http_error(request: Request, exc: StarletteHTTPException):
    if exc.status_code == 404:
        return templates.TemplateResponse(
            request,
            "error.html",
            {**_common("cases", "Not found"), "message": "That page is not in the console."},
            status_code=404,
        )
    return templates.TemplateResponse(
        request,
        "error.html",
        {**_common("cases", "Something failed"), "message": "The page could not be loaded. The case data is still on disk."},
        status_code=exc.status_code,
    )


@app.get("/")
def cases(request: Request):
    return templates.TemplateResponse(
        request,
        "cases.html",
        {**_common("cases", "Cases"), "rows": _case_rows(), "selected": ""},
    )


@app.get("/cases/{customer_id}")
def case_detail(request: Request, customer_id: str):
    customer = next((row for row in _customers() if row["customer_id"] == customer_id), None)
    case = _cases().get(customer_id)
    if customer is None or case is None:
        raise HTTPException(status_code=404)
    decision = case["decision"]
    case_type = decision.get("case_type")
    label, tone = CASE_LABELS.get(case_type, (case_type or "", "info"))
    status_label, status_tone = STATUS_LABELS.get(case["status"], (case["status"], "info"))
    conn = connect(_db())
    try:
        message = conn.execute(
            """
            SELECT subject, body FROM messages
            WHERE case_id = ? ORDER BY at DESC LIMIT 1
            """,
            (case["case_id"],),
        ).fetchone()
        activity = [
            {"at": _when(row[0]), "node": row[1], "summary": row[2]}
            for row in conn.execute(
                "SELECT at, node, summary FROM ledger WHERE case_id = ? ORDER BY at",
                (case["case_id"],),
            )
        ]
    finally:
        conn.close()
    _view = _flow(customer_id, case["status"], case_type or "", label)
    return templates.TemplateResponse(
        request,
        "case.html",
        {
            **_common("cases", customer["company_name"]),
            "rows": _case_rows(),
            "selected": customer_id,
            "company_name": customer["company_name"],
            "domain": customer["company_domain"],
            "mrr": _money(customer["mrr_cents"]),
            "decision": decision,
            "reason": decision.get("reason") or "",
            "case_label": label,
            "tone": tone,
            "status_label": status_label,
            "status_tone": status_tone,
            "customer_id": customer_id,
            "status": case["status"],
            "needs_human": bool(decision.get("needs_human")),
            "facts": _facts(customer_id),
            "message": {"subject": message[0], "body": message[1]} if message else None,
            "draft": None if message else _held_draft(customer_id),
            "activity": activity,
            "flow": _view[0],
            "stages": _view[1],
            "outcome": _view[2],
        },
    )


def _continue(customer_id: str, payload: dict):
    from app.crustdata import get_client
    from app.graph import continue_case, load_customers
    from app.mail import open_mailer

    cfg = load_config()
    if cfg["data_mode"] not in {"saved", "live"}:
        raise HTTPException(status_code=400)
    client = get_client()
    try:
        result = continue_case(
            customer_id,
            payload,
            client=client,
            db_path=_db(),
            customers=load_customers(),
            mailer=open_mailer(),
        )
    finally:
        client.close()
    if result is None:
        raise HTTPException(status_code=404)
    return RedirectResponse(f"/cases/{customer_id}?run=1", status_code=303)


@app.post("/cases/{customer_id}/approve")
def approve_case(customer_id: str):
    return _continue(customer_id, {"approval": "approve"})


@app.post("/cases/{customer_id}/reject")
def reject_case(customer_id: str):
    return _continue(customer_id, {"approval": "reject"})


@app.post("/cases/{customer_id}/reply")
async def record_reply(customer_id: str, request: Request):
    data = parse_qs((await request.body()).decode())
    text = (data.get("text") or [""])[0].strip()
    if not text:
        raise HTTPException(status_code=400)
    return _continue(customer_id, {"reply": {"text": text}})


def _judge_page(request: Request, **fields):
    return templates.TemplateResponse(
        request,
        "judge.html",
        {**_common("judge", "Judge mode"), "domain": "", "mrr": "", "email": "", "message": "", **fields},
    )


@app.get("/judge")
def judge_form(request: Request):
    return _judge_page(request)


@app.post("/judge")
async def judge_submit(request: Request):
    from app.crustdata import get_client
    from app.graph import load_customers, run_customer
    from app.judge import clean_domain, customer_id_for, saved_company_name
    from app.mail import open_mailer

    data = parse_qs((await request.body()).decode())
    domain = clean_domain((data.get("domain") or [""])[0])
    email = (data.get("email") or [""])[0].strip()
    mrr_raw = (data.get("mrr") or [""])[0].strip().replace(",", "").replace("$", "")
    fields = {"domain": domain, "email": email, "mrr": mrr_raw}
    if "." not in domain:
        return _judge_page(request, message="Enter a company website, such as linear.app.", **fields)
    if "@" not in email or " " in email:
        return _judge_page(request, message="Enter an email address for this case only.", **fields)
    try:
        mrr_cents = 0 if not mrr_raw else int(round(float(mrr_raw) * 100))
    except ValueError:
        return _judge_page(request, message="The monthly amount should be a number.", **fields)
    if mrr_cents < 0:
        return _judge_page(request, message="The monthly amount cannot be negative.", **fields)
    cfg = load_config()
    if cfg["data_mode"] not in {"saved", "live"}:
        return _judge_page(request, message="DATA_MODE must be saved or live.", **fields)
    from app.mail import allowlist_from_env

    if os.environ.get("MAIL_MODE") == "agentmail" and email not in allowlist_from_env():
        return _judge_page(
            request,
            message="This demo sends only to the allowlisted address.",
            **fields,
        )
    from app.credits import CreditCapReached
    from app.crustdata import CrustdataError
    from app.judge import company_name_from_identify
    from app.mail import MailError

    client = get_client()
    customer_id = customer_id_for(domain)
    try:
        if cfg["data_mode"] == "live":
            body, _meta = client.identify_company(domain=domain, fresh=True)
            name = company_name_from_identify(body, domain)
            if name is None:
                return _judge_page(
                    request,
                    message="That website did not match exactly one company, so the case was not opened.",
                    **fields,
                )
        else:
            name = saved_company_name(client, domain)
            if name is None:
                return _judge_page(
                    request,
                    message="That website is not in the saved set. A live lookup would spend credits, so it was not run.",
                    **fields,
                )
        if customer_id in _cases():
            return RedirectResponse(f"/cases/{customer_id}", status_code=303)
        row = {
            "customer_id": customer_id,
            "company_name": name,
            "company_domain": domain,
            "mrr_cents": mrr_cents,
            "source": "judge",
            "allowlist": [email],
        }
        customers = load_customers()
        customers[customer_id] = row
        run_customer(
            customer_id,
            client=client,
            db_path=_db(),
            customers=customers,
            mailer=open_mailer(),
            complete=_writer(),
            fresh=cfg["data_mode"] == "live",
        )
    except (CrustdataError, CreditCapReached, MailError) as exc:
        return _judge_page(request, message=str(exc), **fields)
    finally:
        client.close()
    return RedirectResponse(f"/cases/{customer_id}", status_code=303)


@app.post("/fail/{customer_id}")
def fail_payment(customer_id: str, request: Request):
    from app.credits import CreditCapReached
    from app.crustdata import CrustdataError, get_client
    from app.graph import load_customers, run_customer
    from app.mail import MailError, open_mailer

    cfg = load_config()
    if cfg["data_mode"] not in {"saved", "live"}:
        raise HTTPException(status_code=400)
    customers = load_customers()
    if customer_id not in customers:
        raise HTTPException(status_code=404)
    if customer_id in _cases():
        return RedirectResponse(f"/cases/{customer_id}", status_code=303)
    client = get_client()
    try:
        run_customer(
            customer_id,
            client=client,
            db_path=_db(),
            customers=customers,
            mailer=open_mailer(),
            complete=_writer(),
            fresh=cfg["data_mode"] == "live",
        )
    except (CrustdataError, CreditCapReached, MailError) as exc:
        return templates.TemplateResponse(
            request,
            "error.html",
            {**_common("cases", "Lookup stopped"), "message": str(exc)},
            status_code=502,
        )
    finally:
        client.close()
    return RedirectResponse(f"/cases/{customer_id}?run=1", status_code=303)


@app.get("/inbox")
def inbox(request: Request):
    path = _db()
    messages = []
    if path.is_file():
        conn = connect(path)
        try:
            messages = [
                {
                    "subject": row[0],
                    "body": row[1],
                    "direction": row[2],
                    "at": _when(row[3]),
                    "customer_id": row[4],
                    "company_name": row[5] or row[4],
                }
                for row in conn.execute(
                    """
                    SELECT m.subject, m.body, m.direction, m.at, c.customer_id, cu.company_name
                    FROM messages m
                    JOIN cases c ON c.case_id = m.case_id
                    LEFT JOIN customers cu ON cu.customer_id = c.customer_id
                    ORDER BY m.at DESC
                    """
                )
            ]
        finally:
            conn.close()
    return templates.TemplateResponse(
        request,
        "inbox.html",
        {**_common("inbox", "Inbox"), "messages": messages},
    )


@app.get("/ledger")
def ledger_page(request: Request):
    path = _db()
    entries = []
    if path.is_file():
        conn = connect(path)
        try:
            entries = [
                {
                    "at": _when(row[0]),
                    "node": row[1],
                    "summary": row[2],
                    "customer_id": row[3],
                    "company_name": row[4] or row[3],
                }
                for row in conn.execute(
                    """
                    SELECT l.at, l.node, l.summary, c.customer_id, cu.company_name
                    FROM ledger l
                    JOIN cases c ON c.case_id = l.case_id
                    LEFT JOIN customers cu ON cu.customer_id = c.customer_id
                    ORDER BY l.at
                    """
                )
            ]
        finally:
            conn.close()
    return templates.TemplateResponse(
        request,
        "ledger.html",
        {**_common("ledger", "Ledger"), "entries": entries},
    )


@app.get("/credits")
def credits_page(request: Request):
    cfg = load_config()
    report = Ledger(ROOT / "saved" / "credit_ledger.jsonl", hard_cap=cfg["hard_cap"]).report()
    return templates.TemplateResponse(
        request,
        "credits.html",
        {**_common("credits", "Credits"), "report": report},
    )
