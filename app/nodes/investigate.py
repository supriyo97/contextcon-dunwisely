"""Cheapest facts first. Stop when a rule can fire, or when the next call does not fit the budget."""

from __future__ import annotations

from app.crustdata import Crustdata, bare_domain
from app.models import load_policy
from app.rules import decide
from seed.build_seed import company_facts, person_at, person_left, pick_contact


def _profiles(body: object) -> list:
    if isinstance(body, dict) and isinstance(body.get("profiles"), list):
        return body["profiles"]
    return []


def _profile(profiles: list, person_ref: str | None) -> dict | None:
    if not person_ref:
        return None
    for profile in profiles:
        if isinstance(profile, dict) and str(profile.get("crustdata_person_id")) == str(person_ref):
            return profile
    return None


def _people_match(domain: str, employment: str):
    def match(sent: dict) -> bool:
        for condition in (sent.get("filters") or {}).get("conditions") or []:
            field = str(condition.get("field") or "")
            if field.endswith("company_website_domain") and f".{employment}." in field:
                if bare_domain(str(condition.get("value") or "")) == domain:
                    return True
        return False

    return match


def _shutdown_title(body: object, name: str) -> bool:
    titles: list[str] = []

    def walk(node: object) -> None:
        if isinstance(node, dict):
            title = node.get("title") or node.get("article_title")
            if isinstance(title, str):
                titles.append(title)
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(body)
    low_name = name.lower()
    for title in titles:
        low = title.lower()
        if low_name in low and "shut" in low:
            return True
    return False


def _can_pay(client: Crustdata, state: dict, path: str, body: dict) -> bool:
    if client.mode == "saved":
        return True
    return client.estimate(path, body) <= float(state.get("budget_left") or 0) + 1e-9


def _fetch(client: Crustdata, state: dict, path: str, match, live):
    """Return (body, credits) or (None, 0). live() is not called when the estimate does not fit."""
    if client.mode == "saved":
        found = client.find_saved(path, match)
        if found is None:
            return None, 0.0
        body, meta = found
        return body, float(meta.get("credits") or 0)
    estimate_body = live["body"]
    if not _can_pay(client, state, path, estimate_body):
        return "blocked", 0.0
    body, meta = live["call"]()
    return body, float(meta.get("credits") or 0)


def _settled(decision, contact_checked: bool, has_contact: bool) -> bool:
    if decision.rule_id == "R1" and decision.reason.startswith("The company match"):
        return True
    if decision.rule_id in {"R2", "R3", "R4", "R6"}:
        return True
    if decision.rule_id == "R1" and "has left" in decision.reason and contact_checked:
        return True
    if decision.rule_id == "R5" and (contact_checked or not has_contact):
        return True
    return False


def investigate(state: dict, client: Crustdata) -> dict:
    policy = load_policy()
    domain = bare_domain(state.get("company_domain") or "")
    name = str(state.get("company_name") or "")
    signals = list(state.get("signals") or [])
    trace = list(state.get("trace") or [])
    credits = float(state.get("credits_used") or 0)
    budget = float(state.get("budget_left") or 0)
    company = dict(state.get("company") or {})
    customer = {"mrr_cents": int(state.get("mrr_cents") or 0)}
    has_contact = bool(state.get("contact_person_ref"))
    contact_checked = False

    def add(signal_id: str, field: str, value) -> None:
        signals.append({"signal_id": signal_id, "field": field, "value": value})

    def verdict():
        return decide(signals, company, None, customer, policy)

    if int(company.get("match_count") or 0) != 1:
        trace.append("stop:match")
        return {"signals": signals, "trace": trace, "credits_used": credits, "budget_left": budget}

    enrich_body = {"domains": [domain], "fields": ["basic_info", "headcount", "funding", "news"]}
    fetched, spent = _fetch(
        client,
        {**state, "budget_left": budget},
        "/company/enrich",
        lambda sent, domain=domain: domain in [bare_domain(item) for item in (sent.get("domains") or [])],
        {"body": enrich_body, "call": lambda: client.enrich_companies(domains=[domain], fresh=bool(state.get("fresh")))},
    )
    if fetched == "blocked":
        trace.append("budget:enrich")
        return {"signals": signals, "trace": trace, "credits_used": credits, "budget_left": budget}
    trace.append("enrich")
    credits += spent
    budget -= spent
    if isinstance(fetched, list):
        item = None
        for entry in fetched:
            if isinstance(entry, dict) and bare_domain(str(entry.get("matched_on") or "")) == domain:
                item = entry
                break
        facts = company_facts(item) if isinstance(item, dict) else {"status": None, "growth": None, "acquired": False}
        if facts.get("status") is not None:
            add("S-status", "company.status", facts["status"])
        if facts.get("growth") is not None:
            add("S-growth", "company.growth_6m", facts["growth"])
        add("S-acquired", "company.acquired", bool(facts.get("acquired")))

    # Acquisition is checked again after news. A shutdown story beats "acquired".
    # Enrich headlines are not used: one of them says Linear Finance shut down, which is a different company.
    if _settled(verdict(), contact_checked, has_contact) and verdict().rule_id != "R3":
        trace.append("stop:after-enrich")
        return {"signals": signals, "trace": trace, "credits_used": credits, "budget_left": budget}

    if verdict().rule_id == "R3":
        web, spent = _fetch(
            client,
            {**state, "budget_left": budget},
            "/web/search/live",
            lambda sent, name=name: name.lower() in str(sent.get("query") or "").lower() and "shut" in str(sent.get("query") or "").lower(),
            {"body": {"query": f"{name} shut down", "page": 1}, "call": lambda: client.web_search(f"{name} shut down", fresh=bool(state.get("fresh")))},
        )
        if web == "blocked":
            trace.append("budget:web")
        elif web is not None:
            trace.append("web")
            credits += spent
            budget -= spent
            if _shutdown_title(web, name):
                add("S-news", "news.event", "shutdown")
    if _settled(verdict(), contact_checked, has_contact):
        trace.append("stop:after-news")
        return {"signals": signals, "trace": trace, "credits_used": credits, "budget_left": budget}

    if not domain or (not has_contact and state.get("source") != "judge"):
        trace.append("stop:no-contact")
        return {"signals": signals, "trace": trace, "credits_used": credits, "budget_left": budget}

    current_body, spent = _fetch(
        client,
        {**state, "budget_left": budget},
        "/person/search",
        _people_match(domain, "current"),
        {
            "body": client.person_search_body(domain, "current", 5),
            "call": lambda: client.search_people(domain, "current", limit=5, fresh=bool(state.get("fresh"))),
        },
    )
    if current_body == "blocked":
        trace.append("budget:current")
        return {"signals": signals, "trace": trace, "credits_used": credits, "budget_left": budget}
    current_profiles: list = []
    if current_body is not None:
        trace.append("current-finance")
        credits += spent
        budget -= spent
        current_profiles = _profiles(current_body)
        if state.get("source") == "judge" and not has_contact:
            add("S-onfile", "billing_contact.on_file", False)
        add(
            "S-owner",
            "finance_owner.present",
            any(person_at(profile, domain, name) for profile in current_profiles if isinstance(profile, dict)),
        )
        stayed = _profile(current_profiles, state.get("contact_person_ref"))
        if stayed is not None and person_at(stayed, domain, name):
            add("S-left", "contact.left", False)
            contact_checked = True
        owner = pick_contact(current_profiles, domain, name, left=False)
        if owner and owner.get("contact_title"):
            add("S-role", "finance_owner.title", owner["contact_title"])

    if not contact_checked and has_contact:
        past_body, spent = _fetch(
            client,
            {**state, "budget_left": budget},
            "/person/search",
            _people_match(domain, "past"),
            {
                "body": client.person_search_body(domain, "past", 10),
                "call": lambda: client.search_people(domain, "past", limit=10, fresh=bool(state.get("fresh"))),
            },
        )
        if past_body == "blocked":
            trace.append("budget:past")
        elif past_body is not None:
            trace.append("past-finance")
            credits += spent
            budget -= spent
            left_profile = _profile(_profiles(past_body), state.get("contact_person_ref"))
            if left_profile is not None:
                add("S-left", "contact.left", person_left(left_profile, domain, name))
                contact_checked = True

    trace.append("stop:people")
    return {"signals": signals, "trace": trace, "credits_used": credits, "budget_left": budget}
