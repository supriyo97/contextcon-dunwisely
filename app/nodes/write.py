"""Draft the email from signals. The model is optional. A plain template is the fallback."""

from __future__ import annotations

from app.cite import check_citations, strip_citations
from app.llm import EmailDraft, LLMUnavailable


def _signal_map(signals: list[dict]) -> dict[str, dict]:
    found = {}
    for signal in signals:
        found[signal["field"]] = signal
    return found


def _line(text: str, signal: dict | None) -> str:
    cleaned = text.rstrip().rstrip(".")
    if signal is None:
        return cleaned + "."
    return f"{cleaned} [{signal['signal_id']}]."


def _named(company: str, signal: dict | None) -> str:
    if signal is None:
        return company
    return f"{company} [{signal['signal_id']}]"


def template_email(state: dict, vendor: str) -> tuple[str, str]:
    signals = _signal_map(state.get("signals") or [])
    company = state.get("company_name") or "the company"
    case_id = state.get("case_id") or "case"
    case_type = (state.get("decision") or {}).get("case_type")
    subject = f"[DW-{case_id}] {company}"
    named = _named(company, signals.get("company.name"))
    redirect = "A reply asked us to write to you about this bill.\n\n" if state.get("redirect_name") else ""
    if case_type == "CONTACT_LEFT":
        body = "\n\n".join([
            _line(f"The billing contact we have on file for {named} appears to have moved on", signals.get("contact.left")),
            _line(f"{named} still has someone in finance", signals.get("finance_owner.present")),
            f"If the card on file should be updated, reply to this note.\n\n{vendor}",
        ])
    elif case_type == "CARD_ISSUE" and (signals.get("billing_contact.on_file") or {}).get("value") is False:
        body = "\n\n".join([
            _line(f"There is no billing contact on file for {named}", signals.get("company.name")),
            _line(f"{named} still has someone in finance who can update the card", signals.get("finance_owner.present")),
            vendor,
        ])
    elif case_type == "CARD_ISSUE":
        body = "\n\n".join([
            _line(f"{named} is active, and the billing contact is still there", signals.get("company.status")),
            f"The last payment did not go through. Updating the card is enough.\n\n{vendor}",
        ])
    elif case_type == "DISTRESS":
        body = "\n\n".join([
            _line(f"{named} has been shrinking, so a harsher reminder is on hold", signals.get("company.growth_6m")),
            f"If a pause or a smaller plan would help, reply to this note.\n\n{vendor}",
        ])
    elif case_type == "ACQUIRED":
        body = "\n\n".join([
            _line(f"{named} has been acquired", signals.get("company.acquired")),
            f"This note is for the finance team that now owns the bill.\n\n{vendor}",
        ])
    else:
        body = f"This case needs a person to look before any email is sent.\n\n{vendor}"
    return subject, redirect + body


def _intended(state: dict) -> str:
    if state.get("redirect_name"):
        who = state["redirect_name"]
        if state.get("redirect_hint"):
            who = f"{who}, {state['redirect_hint']}"
        return f"Intended for: {who} at {state.get('company_name')}"
    title = None
    for signal in state.get("signals") or []:
        if signal["field"] == "finance_owner.title":
            title = signal["value"]
    who = title or "the finance team"
    return f"Intended for: {who} at {state.get('company_name')}"


def _ask_model(complete, state: dict, signals: list[dict], vendor: str, errors: list[str] | None) -> dict | None:
    lines = [f"{signal['signal_id']} {signal['field']}={signal['value']}" for signal in signals]
    note = ""
    if errors:
        note = " The previous draft failed: " + " ".join(errors)
    try:
        draft = complete(
            "write_email",
            {
                "token": f"DW-{state.get('case_id')}",
                "vendor": vendor,
                "case_type": (state.get("decision") or {}).get("case_type"),
                "company": state.get("company_name"),
                "signals": "\n".join(lines) + note,
            },
        )
    except LLMUnavailable:
        return None
    if isinstance(draft, EmailDraft):
        return {"subject": draft.subject, "body": draft.body}
    if isinstance(draft, dict):
        return {"subject": str(draft.get("subject") or ""), "body": str(draft.get("body") or "")}
    return None


def write(state: dict, vendor: str, complete=None) -> dict:
    signals = list(state.get("signals") or [])
    if not any(signal["field"] == "company.name" for signal in signals):
        signals.append({"signal_id": "S-company", "field": "company.name", "value": state.get("company_name")})
    known = {signal["signal_id"] for signal in signals}
    company = state.get("company_name") or ""
    subject, body = template_email({**state, "signals": signals}, vendor)
    used = "template"
    if state.get("redirect_name"):
        complete = None
    if complete is not None:
        errors: list[str] | None = None
        for _ in range(2):
            draft = _ask_model(complete, state, signals, vendor, errors)
            if draft is None:
                break
            errors = check_citations(draft["body"], known, company)
            token = f"[DW-{state.get('case_id')}]"
            if not errors and token in draft["subject"]:
                subject, body = draft["subject"], draft["body"]
                used = "model"
                break
    rendered = _intended({**state, "signals": signals}) + "\n\n" + strip_citations(body)
    trace = list(state.get("trace") or [])
    trace.append(f"write:{used}")
    return {
        "signals": signals,
        "draft": {
            "subject": subject,
            "body": body,
            "rendered": rendered,
            "source": used,
            "to_email": None,
            "intended_for": _intended({**state, "signals": signals}),
        },
        "trace": trace,
    }
