"""Identify the company. More than one match stops the case later as unverifiable."""

from __future__ import annotations

from app.crustdata import Crustdata, bare_domain


def _item(body: object, key: str) -> dict | None:
    if not isinstance(body, list):
        return None
    for item in body:
        if not isinstance(item, dict):
            continue
        matched = str(item.get("matched_on") or "")
        if bare_domain(matched) == key or matched.lower() == key.lower():
            return item
    if len(body) == 1 and isinstance(body[0], dict):
        return body[0]
    return None


def _within_budget(client: Crustdata, state: dict, path: str, body: dict) -> bool:
    if client.mode == "saved":
        return True
    return client.estimate(path, body) <= float(state.get("budget_left") or 0) + 1e-9


def resolve(state: dict, client: Crustdata) -> dict:
    domain = bare_domain(state.get("company_domain") or "")
    name = str(state.get("company_name") or "")
    trace = list(state.get("trace") or [])
    if domain:
        match = lambda sent, domain=domain: domain in [bare_domain(item) for item in (sent.get("domains") or [])]
        live_body = {"domains": [domain]}
        key = domain
    else:
        match = lambda sent, name=name: name in (sent.get("names") or [])
        live_body = {"names": [name]}
        key = name

    if client.mode == "saved":
        found = client.find_saved("/company/identify", match)
    elif not _within_budget(client, state, "/company/identify", live_body):
        trace.append("budget:identify")
        return {
            "company": {"match_count": 0, "confidence": None},
            "signals": _match_signals(state, 0, None),
            "trace": trace,
        }
    else:
        if domain:
            body, meta = client.identify_company(domain=domain, fresh=bool(state.get("fresh")))
        else:
            body, meta = client.identify_company(name=name, fresh=bool(state.get("fresh")))
        found = (body, meta)

    trace.append("identify")
    if found is None:
        return {
            "company": {"match_count": 0, "confidence": None},
            "signals": _match_signals(state, 0, None),
            "trace": trace,
        }
    body, meta = found
    item = _item(body, key) or {}
    matches = item.get("matches") if isinstance(item.get("matches"), list) else []
    confidence = None
    if matches and isinstance(matches[0], dict):
        confidence = matches[0].get("confidence_score")
    spent = float(meta.get("credits") or 0)
    return {
        "company": {"match_count": len(matches), "confidence": confidence},
        "signals": _match_signals(state, len(matches), confidence),
        "credits_used": float(state.get("credits_used") or 0) + spent,
        "budget_left": float(state.get("budget_left") or 0) - spent,
        "trace": trace,
    }


def _match_signals(state: dict, matches: int, confidence) -> list:
    signals = [
        signal for signal in (state.get("signals") or [])
        if signal.get("field") not in {"company.match_count", "company.confidence"}
    ]
    signals.append({"signal_id": "S-matches", "field": "company.match_count", "value": matches})
    if confidence is not None:
        signals.append({"signal_id": "S-confidence", "field": "company.confidence", "value": confidence})
    return signals
