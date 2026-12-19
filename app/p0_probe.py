"""One-shot P0 calls. Saves responses. Stops at the credit cap. Not the product client."""

from __future__ import annotations

import json
import time
from pathlib import Path

import httpx

from app.config import ROOT, load_config

BASE = "https://api.crustdata.com"
CAP_DEFAULT = 50.0
PAUSE_SECONDS = 13


def would_exceed(spent: float, estimate: float, cap: float) -> bool:
    return spent + estimate > cap


def _credits(headers: httpx.Headers) -> float | None:
    raw = headers.get("x-credits-used")
    if raw is None or raw == "":
        return None
    return float(raw)


def _dump(path: Path, status: int, headers: httpx.Headers, body) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    kept = {
        key: value
        for key, value in headers.items()
        if key.lower().startswith("x-") or key.lower() in {"retry-after", "content-type"}
    }
    path.write_text(
        json.dumps(
            {"status": status, "credits_header": _credits(headers), "headers": kept, "body": body},
            indent=2,
            default=str,
        )
        + "\n"
    )


def _request(
    client: httpx.Client,
    method: str,
    url: str,
    *,
    estimate: float,
    spent: float,
    cap: float,
    dest: Path,
    json_body: dict | None = None,
) -> tuple[float, int, object]:
    if would_exceed(spent, estimate, cap):
        raise SystemExit(
            f"Stopped before {url}. Spent {spent} + estimate {estimate} would pass the cap {cap}."
        )
    response = client.request(method, url, json=json_body)
    if response.status_code == 429:
        time.sleep(int(response.headers.get("retry-after") or PAUSE_SECONDS))
        response = client.request(method, url, json=json_body)
    try:
        body = response.json()
    except json.JSONDecodeError:
        body = {"raw": response.text[:2000]}
    _dump(dest, response.status_code, response.headers, body)
    used = _credits(response.headers)
    added = used if used is not None else 0.0
    print(f"{response.status_code} {url} credits_header={used} total={spent + added:.2f} -> {dest.relative_to(ROOT)}")
    return spent + added, response.status_code, body


def _person_filter(employment: str) -> dict:
    prefix = f"experience.employment_details.{employment}"
    return {
        "filters": {
            "op": "and",
            "conditions": [
                {"field": f"{prefix}.company_website_domain", "type": "=", "value": "retool.com"},
                {"field": f"{prefix}.function_category", "type": "=", "value": "Finance"},
            ],
        },
        "limit": 5,
        "fields": ["crustdata_person_id", "basic_profile", "experience"],
    }


def _first_person_id(body: object) -> int | None:
    if not isinstance(body, dict):
        return None
    profiles = body.get("profiles")
    if not isinstance(profiles, list):
        return None
    for profile in profiles:
        if isinstance(profile, dict) and profile.get("crustdata_person_id") is not None:
            return int(profile["crustdata_person_id"])
    return None


def _require_ascii(value: str, name: str) -> None:
    if any(ord(char) > 127 for char in value):
        raise SystemExit(
            f"{name} contains a character that is not plain text. Copy it again into .env. Do not paste it into chat."
        )


def main() -> None:
    cfg = load_config()
    _require_ascii(cfg["crustdata_key"], "CRUSTDATA_API_KEY")
    _require_ascii(cfg["llm_key"], "LLM_PRIMARY_KEY")
    cap = cfg["credit_cap"]
    saved = ROOT / "saved"
    private = saved / "private"
    spent = 0.0
    crust = httpx.Client(
        timeout=60.0,
        headers={
            "authorization": f"Bearer {cfg['crustdata_key']}",
            "content-type": "application/json",
            "x-api-version": cfg["crustdata_version"],
        },
    )
    try:
        spent, _, _ = _request(
            crust, "GET", f"{BASE}/account/endpoints",
            estimate=0, spent=spent, cap=cap, dest=saved / "account_endpoints.json",
        )
        time.sleep(PAUSE_SECONDS)
        spent, _, _ = _request(
            crust, "POST", f"{BASE}/company/identify",
            estimate=0.2, spent=spent, cap=cap,
            dest=saved / "company_identify_retool.json",
            json_body={"domains": ["retool.com"]},
        )
        time.sleep(PAUSE_SECONDS)
        spent, _, _ = _request(
            crust, "POST", f"{BASE}/company/identify",
            estimate=0.2, spent=spent, cap=cap,
            dest=saved / "company_identify_apex.json",
            json_body={"names": ["Apex"]},
        )
        time.sleep(PAUSE_SECONDS)
        spent, _, _ = _request(
            crust, "POST", f"{BASE}/company/enrich",
            estimate=4, spent=spent, cap=cap,
            dest=saved / "company_enrich.json",
            json_body={
                "domains": ["retool.com", "linear.app"],
                "fields": ["basic_info", "headcount", "funding", "news"],
            },
        )
        time.sleep(PAUSE_SECONDS)
        spent, status, current = _request(
            crust, "POST", f"{BASE}/person/search",
            estimate=1.15, spent=spent, cap=cap,
            dest=private / "person_search_current.json",
            json_body=_person_filter("current"),
        )
        time.sleep(PAUSE_SECONDS)
        spent, _, _ = _request(
            crust, "POST", f"{BASE}/person/search",
            estimate=1.15, spent=spent, cap=cap,
            dest=private / "person_search_past.json",
            json_body=_person_filter("past"),
        )
        person_id = _first_person_id(current) if status == 200 else None
        if person_id is None:
            print("No person id in the current-finance search. Skipped person enrich.")
        else:
            time.sleep(PAUSE_SECONDS)
            spent, _, _ = _request(
                crust, "POST", f"{BASE}/person/enrich",
                estimate=1, spent=spent, cap=cap,
                dest=private / "person_enrich.json",
                json_body={"crustdata_person_ids": [person_id], "fields": ["basic_profile", "experience"]},
            )
    finally:
        crust.close()

    llm_body = {
        "messages": [{"role": "user", "content": 'Return a JSON object {"ok": true} and nothing else.'}],
        "response_format": {"type": "json_object"},
    }
    for label, base, key, model in (
        ("primary", cfg["llm_base"], cfg["llm_key"], cfg["llm_model"]),
        ("backup", cfg["llm_backup_base"], cfg["llm_backup_key"], cfg["llm_backup_model"]),
    ):
        url = base.rstrip("/") + "/chat/completions"
        with httpx.Client(timeout=60.0, headers={"authorization": f"Bearer {key}"}) as client:
            response = client.post(url, json={**llm_body, "model": model})
        try:
            body = response.json()
        except json.JSONDecodeError:
            body = {"raw": response.text[:2000]}
        _dump(saved / f"llm_{label}.json", response.status_code, response.headers, body)
        print(f"{response.status_code} {model} -> saved/llm_{label}.json")

    print(f"Crustdata credits recorded from headers: {spent:.2f} / cap {cap:.0f}")


if __name__ == "__main__":
    main()
