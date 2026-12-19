"""A judge types a domain. There is no billing contact on file."""

from __future__ import annotations

from app.crustdata import bare_domain


def clean_domain(raw: str) -> str:
    text = (raw or "").strip().lower()
    text = text.removeprefix("https://").removeprefix("http://")
    text = text.split("/")[0].split("?")[0]
    if text.startswith("www."):
        text = text[4:]
    return bare_domain(text) if text else ""


def customer_id_for(domain: str) -> str:
    return "J-" + domain.replace(".", "-")


def company_name_from_identify(body: object, domain: str) -> str | None:
    if not isinstance(body, list):
        return None
    for item in body:
        if not isinstance(item, dict):
            continue
        if bare_domain(str(item.get("matched_on") or "")) != domain:
            continue
        matches = item.get("matches") or []
        if len(matches) != 1 or not isinstance(matches[0], dict):
            return None
        info = (matches[0].get("company_data") or {}).get("basic_info") or {}
        name = info.get("name") if isinstance(info, dict) else None
        return str(name) if name else domain
    return None


def saved_company_name(client, domain: str) -> str | None:
    found = client.find_saved(
        "/company/identify",
        lambda sent, domain=domain: domain in [bare_domain(item) for item in (sent.get("domains") or [])],
    )
    if found is None:
        return None
    body = found[0]
    if not isinstance(body, list):
        return None
    for item in body:
        if not isinstance(item, dict):
            continue
        if bare_domain(str(item.get("matched_on") or "")) != domain:
            continue
        matches = item.get("matches") or []
        if not matches or not isinstance(matches[0], dict):
            return None
        info = (matches[0].get("company_data") or {}).get("basic_info") or {}
        name = info.get("name") if isinstance(info, dict) else None
        return str(name) if name else domain
    return None
