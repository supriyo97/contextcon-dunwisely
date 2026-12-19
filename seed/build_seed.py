"""Plan the customer list, then fetch it after a separate go.

`python -m seed.build_seed` prints the calls and the credit estimate. It does not
call Crustdata. `python -m seed.build_seed --run` spends the seed bucket, cap 400.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import yaml

from app.config import ROOT
from app.crustdata import ENRICH_FIELDS, Crustdata, bare_domain, employer_domain, six_month_growth_fraction
from app.credits import Ledger

SEED_CAP = 400.0
PAST_LIMIT = 10
CURRENT_LIMIT = 5
IDENTIFY_EACH = 0.2
ENRICH_EACH = 2.0
SEARCH_EACH = 0.23
PERSON_ENRICH = 1.0
WEB_EACH = 1.0
YAML_PATH = ROOT / "seed" / "seed_companies.yaml"


class SeedCap(Exception):
    def __init__(self, total: float, cap: float) -> None:
        self.total = total
        self.cap = cap
        super().__init__(f"Seed plan is {total} credits and the cap is {cap}. No calls were made.")


def load_candidates(path: Path | None = None) -> list[dict]:
    file = YAML_PATH if path is None else path
    loaded = yaml.safe_load(file.read_text(encoding="utf-8"))
    rows = []
    for row in loaded.get("candidates") or []:
        if not row.get("name"):
            continue
        rows.append(row)
    return rows


def unique_domains(candidates: list[dict], *, role: str | None = None) -> list[str]:
    found: list[str] = []
    for row in candidates:
        if role is not None and row.get("role") != role:
            continue
        if not row.get("domain"):
            continue
        domain = bare_domain(row["domain"])
        if domain not in found:
            found.append(domain)
    return found


def domains_for(candidates: list[dict], expected: str, *, role: str | None = None) -> list[str]:
    found: list[str] = []
    for row in candidates:
        if row.get("expected") != expected or not row.get("domain"):
            continue
        if role is not None and row.get("role") != role:
            continue
        domain = bare_domain(row["domain"])
        if domain not in found:
            found.append(domain)
    return found


def names_by_domain(candidates: list[dict]) -> dict[str, str]:
    found = {}
    for row in candidates:
        if row.get("domain"):
            found[bare_domain(row["domain"])] = row["name"]
    return found


def row_name(candidates: list[dict], domain: str) -> str:
    return names_by_domain(candidates).get(domain, "")


def names_only(candidates: list[dict], *, role: str | None = None) -> list[str]:
    found: list[str] = []
    for row in candidates:
        if row.get("domain"):
            continue
        if role is not None and row.get("role") != role:
            continue
        if row["name"] not in found:
            found.append(row["name"])
    return found


def saved_enrich_domains(probe_dir: Path) -> set[str]:
    path = probe_dir / "company_enrich.json"
    if not path.is_file():
        return set()
    body = json.loads(path.read_text())["body"]
    if not isinstance(body, list):
        return set()
    return {item.get("matched_on") for item in body if isinstance(item, dict)}


def plan(candidates: list[dict], client: Crustdata) -> list[dict]:
    """One row per request. Cached rows have credits 0. Person backups wait."""
    client.seed_probe()
    known_enrich = saved_enrich_domains(client.probe_dir)
    rows: list[dict] = []

    def add(kind: str, label: str, path: str, body: dict | None, estimate: float, *, when: str, cached: bool | None = None) -> None:
        is_cached = _cached(client, "POST", path, body) if cached is None else cached
        if kind == "enrich" and label in known_enrich:
            is_cached = True
        rows.append(
            {
                "kind": kind,
                "label": label,
                "estimate": 0.0 if is_cached else estimate,
                "cached": is_cached,
                "when": when,
            }
        )

    for domain in unique_domains(candidates):
        add("identify", domain, "/company/identify", {"domains": [domain]}, IDENTIFY_EACH, when="now")
    for name in names_only(candidates, role="primary"):
        add("identify", name, "/company/identify", {"names": [name]}, IDENTIFY_EACH, when="now")
    for name in names_only(candidates, role="backup"):
        add("identify", name, "/company/identify", {"names": [name]}, IDENTIFY_EACH, when="if the primary name fails")

    for domain in unique_domains(candidates):
        body = {"domains": [domain], "fields": list(ENRICH_FIELDS)}
        add("enrich", domain, "/company/enrich", body, ENRICH_EACH, when="now")

    for domain in domains_for(candidates, "CONTACT_LEFT", role="primary"):
        narrow = client.person_search_body(domain, "past", CURRENT_LIMIT)
        wide = client.person_search_body(domain, "past", PAST_LIMIT)
        already = _cached(client, "POST", "/person/search", wide) or _cached(client, "POST", "/person/search", narrow)
        add("person_search_past", domain, "/person/search", None, round(SEARCH_EACH * PAST_LIMIT, 4), when="now", cached=already)
        enrich_saved = domain == "retool.com" and (client.probe_dir / "private" / "person_enrich.json").is_file()
        add("person_enrich", domain, "/person/enrich", None, PERSON_ENRICH, when="now, one person from that search", cached=enrich_saved)
    for domain in domains_for(candidates, "CONTACT_LEFT", role="backup"):
        body = client.person_search_body(domain, "past", PAST_LIMIT)
        add("person_search_past", domain, "/person/search", body, round(SEARCH_EACH * PAST_LIMIT, 4), when="if a contact-left primary fails")

    primaries = set(unique_domains(candidates, role="primary"))
    for domain in unique_domains(candidates):
        body = client.person_search_body(domain, "current", CURRENT_LIMIT)
        when = "now" if domain in primaries else "if a primary of that case type fails"
        add("person_search_current", domain, "/person/search", body, round(SEARCH_EACH * CURRENT_LIMIT, 4), when=when)

    for expected in ("DEAD", "ACQUIRED"):
        for domain in domains_for(candidates, expected, role="primary"):
            add("web_search", domain, "/web/search/live", {"query": domain, "page": 1}, WEB_EACH, when="only if enrich does not already show it")
    return rows


def total(rows: list[dict], *, when: str | None = None) -> float:
    chosen = rows if when is None else [row for row in rows if row["when"] == when or (when == "now" and row["when"].startswith("now"))]
    return round(sum(row["estimate"] for row in chosen), 4)


def require_under_cap(rows: list[dict], cap: float = SEED_CAP) -> float:
    spent = total(rows)
    if spent > cap:
        raise SeedCap(spent, cap)
    return spent


def format_plan(candidates: list[dict], rows: list[dict]) -> str:
    lines = [f"Seed plan. {len(candidates)} named candidates. Cap {SEED_CAP:.0f}."]
    lines.append("")
    lines.append("Companies")
    for row in candidates:
        domain = row.get("domain") or "(name only)"
        lines.append(
            f"  {row['role']:7} {row['expected']:14} {row['name']}  {domain}  ${row['mrr_usd']}"
        )
    lines.append("")
    lines.append("Calls")
    for row in rows:
        state = "saved" if row["cached"] else f"{row['estimate']} credits"
        lines.append(f"  {row['kind']:22} {row['label']:16} {state:16} {row['when']}")
    now = total(rows, when="now")
    later = round(total(rows) - now, 4)
    lines.append("")
    lines.append(f"If we run the primaries now: {now} credits.")
    lines.append(f"Held back for backups and for news we may not need: {later} credits.")
    lines.append(f"Everything in this list, if every backup is also fetched: {total(rows)} credits.")
    return "\n".join(lines)


def classify_saved(expected: str, *, matches: int, status: str | None, growth, acquired: bool, leaver: bool | None, finance_owner: bool | None) -> str:
    """The fact check used before the rules engine exists. Returns a case type or UNVERIFIABLE."""
    if matches != 1:
        return "UNVERIFIABLE"
    if status == "deleted":
        return "DEAD"
    if acquired:
        return "ACQUIRED"
    if expected == "CONTACT_LEFT":
        if leaver and finance_owner:
            return "CONTACT_LEFT"
        return "UNVERIFIABLE"
    if growth is not None and growth <= -0.15:
        return "DISTRESS"
    if expected == "CARD_ISSUE" and finance_owner and status == "active":
        return "CARD_ISSUE"
    if expected in {"DEAD", "ACQUIRED"}:
        return "UNVERIFIABLE"
    return "UNVERIFIABLE"


def job_is_company(job: dict, domain: str, name: str = "") -> bool:
    """A short link such as bit.ly still counts when the job names the company."""
    host = employer_domain(job) or ""
    if host == domain or (domain and host.endswith("." + domain)):
        return True
    company = str(job.get("name") or "").strip().lower()
    return bool(name) and company == name.strip().lower()


def _current_jobs(profile: dict) -> list:
    current = ((profile.get("experience") or {}).get("employment_details") or {}).get("current") or []
    return [job for job in current if isinstance(job, dict)]


def person_left(profile: dict, domain: str, name: str = "") -> bool:
    jobs = _current_jobs(profile)
    if not jobs:
        return False
    return not any(job_is_company(job, domain, name) for job in jobs)


def person_at(profile: dict, domain: str, name: str = "") -> bool:
    return any(job_is_company(job, domain, name) for job in _current_jobs(profile))


def company_facts(item: dict) -> dict:
    matches = item.get("matches") if isinstance(item.get("matches"), list) else []
    if len(matches) != 1:
        return {"status": None, "growth": None, "acquired": False, "matches": len(matches)}
    match = matches[0].get("company_data") if isinstance(matches[0], dict) else {}
    if not isinstance(match, dict):
        match = {}
    funding = match.get("funding") if isinstance(match.get("funding"), dict) else {}
    acquired = funding.get("acquired_by")
    basic = match.get("basic_info") if isinstance(match.get("basic_info"), dict) else {}
    acquirer = None
    acquired_on = None
    if isinstance(acquired, list) and acquired and isinstance(acquired[0], dict):
        acquirer = acquired[0].get("name")
        acquired_on = acquired[0].get("date")
    return {
        "status": basic.get("status"),
        "growth": six_month_growth_fraction(match),
        "acquired": isinstance(acquired, list) and len(acquired) > 0,
        "acquirer": acquirer,
        "acquired_on": acquired_on,
        "matches": 1,
    }


def _cached(client: Crustdata, method: str, path: str, body: dict | None) -> bool:
    if body is None:
        return False
    return client._read_cache(method, path, body) is not None


def live_labels(rows: list[dict], kind: str) -> list[str]:
    """Requests that still cost credits. Backups and conditional news stay out."""
    found = []
    for row in rows:
        if row["kind"] != kind or row["cached"] or not str(row["when"]).startswith("now"):
            continue
        found.append(row["label"])
    return found


NEED = {
    "CONTACT_LEFT": 3,
    "CARD_ISSUE": 2,
    "DISTRESS": 2,
    "DEAD": 1,
    "ACQUIRED": 1,
    "UNVERIFIABLE": 1,
}


def first_leaver_id(profiles: list, domain: str, name: str = "") -> int | None:
    for profile in profiles:
        if isinstance(profile, dict) and person_left(profile, domain, name):
            person_id = profile.get("crustdata_person_id")
            if person_id is not None:
                return int(person_id)
    return None


def enrich_shows_left(body: object, domain: str) -> bool | None:
    if not isinstance(body, list) or not body or not isinstance(body[0], dict):
        return None
    matches = body[0].get("matches") or []
    if not matches or not isinstance(matches[0], dict):
        return None
    person = matches[0].get("person_data") if isinstance(matches[0].get("person_data"), dict) else {}
    current = ((person.get("experience") or {}).get("employment_details") or {}).get("current") or []
    if not isinstance(current, list) or not current:
        return None
    domains = {employer_domain(job) for job in current if isinstance(job, dict)}
    domains.discard(None)
    if not domains:
        return None
    return domain not in domains


def titles_from(body: object, limit: int = 8) -> list[str]:
    found: list[str] = []

    def walk(node: object) -> None:
        if len(found) >= limit:
            return
        if isinstance(node, dict):
            title = node.get("title") or node.get("article_title")
            url = node.get("url") or node.get("link") or node.get("article_url")
            if isinstance(title, str) and isinstance(url, str):
                found.append(f"{title} — {url}")
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(body)
    return found


def page_supports(body: object, name: str, words: tuple[str, ...]) -> str | None:
    name_l = name.lower()
    for line in titles_from(body, limit=20):
        low = line.lower()
        if name_l in low and any(word in low for word in words):
            return line
    return None


def index_items(body: object) -> dict[str, dict]:
    indexed = {}
    if not isinstance(body, list):
        return indexed
    for item in body:
        if not isinstance(item, dict):
            continue
        matched = item.get("matched_on")
        if isinstance(matched, str) and matched:
            key = bare_domain(matched) if "." in matched else matched.lower()
            indexed[key] = item
        matches = item.get("matches") if isinstance(item.get("matches"), list) else []
        if matches and isinstance(matches[0], dict):
            data = matches[0].get("company_data") if isinstance(matches[0].get("company_data"), dict) else {}
            basic = data.get("basic_info") if isinstance(data.get("basic_info"), dict) else {}
            primary = basic.get("primary_domain")
            if isinstance(primary, str) and primary:
                indexed[bare_domain(primary)] = item
    return indexed


def load_probe_index(probe_dir: Path) -> tuple[dict, dict, dict]:
    enrich = {}
    past = {}
    current = {}
    enrich_path = probe_dir / "company_enrich.json"
    if enrich_path.is_file():
        enrich = index_items(json.loads(enrich_path.read_text())["body"])
    past_path = probe_dir / "private" / "person_search_past.json"
    if past_path.is_file():
        past["retool.com"] = json.loads(past_path.read_text())["body"]
    current_path = probe_dir / "private" / "person_search_current.json"
    if current_path.is_file():
        current["retool.com"] = json.loads(current_path.read_text())["body"]
    return enrich, past, current


def judge_row(row: dict, facts: dict, people: dict, news: dict) -> dict:
    domain = bare_domain(row["domain"]) if row.get("domain") else ""
    expected = row["expected"]
    if not domain:
        identify = facts.get(row["name"].lower()) or {}
        matches = identify.get("matches", 0)
        actual = classify_saved(expected, matches=matches, status=None, growth=None, acquired=False, leaver=None, finance_owner=None)
        return {**row, "actual": actual, "status": "PASS" if actual == expected else "FAIL", "key_facts": [f"identify matches: {matches}"]}
    company = facts.get(domain, {"matches": 0, "status": None, "growth": None, "acquired": False})
    searched = people.get(domain, {})
    leaver = searched.get("leaver")
    owner = searched.get("finance_owner")
    acquired = company["acquired"]
    news_line = news.get(domain)
    if expected == "DEAD" and company["status"] != "deleted" and news_line:
        actual = "DEAD"
    elif expected == "ACQUIRED" and not acquired and news_line:
        actual = "ACQUIRED"
    else:
        actual = classify_saved(
            expected,
            matches=company["matches"],
            status=company["status"],
            growth=company["growth"],
            acquired=acquired,
            leaver=leaver,
            finance_owner=owner,
        )
    growth = company["growth"]
    growth_text = "missing" if growth is None else f"{growth:.1%}"
    key_facts = [
        f"matches: {company['matches']}",
        f"status: {company['status']}",
        f"six-month growth: {growth_text}",
        f"acquired_by: {company.get('acquirer') or 'none'}" + (f" on {company.get('acquired_on')}" if company.get("acquired_on") else ""),
        f"former finance person left: {leaver}",
        f"current finance person: {owner}",
    ]
    if news_line:
        key_facts.append(f"news title: {news_line}")
    return {
        **row,
        "actual": actual,
        "status": "PASS" if actual == expected else "FAIL",
        "key_facts": key_facts,
    }


def format_report(results: list[dict], credits: float) -> str:
    lines = ["# Seed report", "", f"Credits spent on this run's ledger: {credits}. Cap 400.", ""]
    for expected in NEED:
        lines.append(f"## {expected}")
        rows = [row for row in results if row["expected"] == expected]
        passed = sum(1 for row in rows if row["status"] == "PASS" and row.get("role") == "primary")
        passed += sum(1 for row in rows if row["status"] == "PASS" and row.get("role") == "backup")
        lines.append(f"Passing rows: {passed}. Wanted {NEED[expected]}.")
        for row in rows:
            lines.append(f"- {row['status']} {row['role']} {row['name']} — got {row['actual']}")
            for fact in row["key_facts"]:
                lines.append(f"  - {fact}")
        if passed < NEED[expected]:
            lines.append("- DROPPED from the demo if no backup remains.")
        lines.append("")
    lines.append("Names of people are not in this file. The email will not say where a former employee went.")
    return "\n".join(lines)


def run() -> None:
    from app.config import load_config
    from app.credits import CreditCapReached
    from app.crustdata import CrustdataError

    cfg = load_config()
    ledger = Ledger(
        ROOT / "saved" / "credit_ledger.jsonl",
        bucket_name="seed",
        hard_cap=cfg["hard_cap"],
        tremor_cap=cfg["tremor_cap"],
        tremor_enabled=False,
    )
    client = Crustdata(
        key=cfg["crustdata_key"],
        version=cfg["crustdata_version"],
        mode="live",
        ledger=ledger,
    )
    candidates = load_candidates()
    rows = plan(candidates, client)
    now_cost = total(rows, when="now")
    if ledger.spent("seed") + now_cost > SEED_CAP:
        raise SeedCap(ledger.spent("seed") + now_cost, SEED_CAP)
    print(f"Running primaries. Estimate {now_cost} credits. Seed bucket already spent {ledger.spent('seed')}.")
    enrich, past, current = load_probe_index(client.probe_dir)
    identify: dict[str, dict] = {}
    try:
        domains = [label for label in live_labels(rows, "identify") if "." in label]
        if domains:
            print(f"identify {len(domains)} domains")
            body, meta = client.identify_domains(domains)
            print(f"  credits {meta['credits']}")
            identify.update(index_items(body))
        for name in live_labels(rows, "identify"):
            if "." in name:
                continue
            print(f"identify name {name}")
            body, meta = client.identify_company(name=name)
            print(f"  credits {meta['credits']}")
            identify.update(index_items(body))
        enrich_domains = live_labels(rows, "enrich")
        if enrich_domains:
            print(f"enrich {len(enrich_domains)} domains")
            body, meta = client.enrich_companies(domains=enrich_domains)
            print(f"  credits {meta['credits']}")
            enrich.update(index_items(body))
        for domain in live_labels(rows, "person_search_past"):
            print(f"past finance {domain}")
            body, meta = client.search_people(domain, employment="past", limit=PAST_LIMIT)
            print(f"  credits {meta['credits']} profiles {len(body.get('profiles') or [])}")
            past[domain] = body
            person_id = first_leaver_id(body.get("profiles") or [], domain, row_name(candidates, domain))
            if person_id is None:
                continue
            print(f"enrich one former finance person at {domain}")
            enriched, meta = client.enrich_person(person_id)
            print(f"  credits {meta['credits']}")
            past[domain]["enrich_left"] = enrich_shows_left(enriched, domain)
        for domain in live_labels(rows, "person_search_current"):
            print(f"current finance {domain}")
            body, meta = client.search_people(domain, employment="current", limit=CURRENT_LIMIT)
            print(f"  credits {meta['credits']} profiles {len(body.get('profiles') or [])}")
            current[domain] = body
    except (CrustdataError, CreditCapReached) as exc:
        print(f"Stopped: {exc}")

    facts = {}
    for domain in unique_domains(candidates):
        item = enrich.get(domain) or identify.get(domain)
        facts[domain] = company_facts(item) if isinstance(item, dict) else {"matches": 0, "status": None, "growth": None, "acquired": False}
    for name in names_only(candidates):
        item = identify.get(name.lower()) or identify.get(name)
        count = 0
        if isinstance(item, dict):
            count = len(item.get("matches") or [])
        facts[name.lower()] = {"matches": count}

    people = {}
    for domain in unique_domains(candidates):
        past_body = past.get(domain) or {}
        current_body = current.get(domain) or {}
        profiles = past_body.get("profiles") if isinstance(past_body, dict) else None
        currents = current_body.get("profiles") if isinstance(current_body, dict) else None
        called = row_name(candidates, domain)
        leaver = any(person_left(profile, domain, called) for profile in profiles) if isinstance(profiles, list) else None
        if isinstance(past_body, dict) and past_body.get("enrich_left") is False:
            leaver = False
        owner = any(person_at(profile, domain, called) for profile in currents) if isinstance(currents, list) else None
        people[domain] = {"leaver": leaver, "finance_owner": owner}

    news: dict[str, str] = {}

    def search_news(row: dict) -> None:
        if not row.get("domain"):
            return
        domain = bare_domain(row["domain"])
        company = facts.get(domain, {})
        if row["expected"] == "DEAD" and company.get("status") == "deleted":
            return
        if row["expected"] == "ACQUIRED" and company.get("acquired"):
            return
        query = f"{row['name']} shut down" if row["expected"] == "DEAD" else f"{row['name']} acquired"
        print(f"web search {query}")
        body, meta = client.web_search(query)
        print(f"  credits {meta['credits']}")
        words = ("shut", "wind", "clos") if row["expected"] == "DEAD" else ("acquir",)
        hit = page_supports(body, row["name"], words)
        if hit:
            news[domain] = hit

    def remember_people(domain: str) -> None:
        past_body = past.get(domain) or {}
        current_body = current.get(domain) or {}
        profiles = past_body.get("profiles") if isinstance(past_body, dict) else None
        currents = current_body.get("profiles") if isinstance(current_body, dict) else None
        called = row_name(candidates, domain)
        leaver = any(person_left(profile, domain, called) for profile in profiles) if isinstance(profiles, list) else None
        if isinstance(past_body, dict) and past_body.get("enrich_left") is False:
            leaver = False
        owner = any(person_at(profile, domain, called) for profile in currents) if isinstance(currents, list) else None
        people[domain] = {"leaver": leaver, "finance_owner": owner}

    try:
        for row in candidates:
            if row.get("role") == "primary" and row["expected"] in {"DEAD", "ACQUIRED"}:
                search_news(row)
    except (CrustdataError, CreditCapReached) as exc:
        print(f"News stopped: {exc}")

    for domain in unique_domains(candidates):
        remember_people(domain)
    results = [judge_row(row, facts, people, news) for row in candidates if row.get("role") == "primary"]
    try:
        for expected, wanted in NEED.items():
            got = sum(1 for row in results if row["expected"] == expected and row["status"] == "PASS")
            if got >= wanted:
                continue
            for backup in candidates:
                if backup.get("expected") != expected or backup.get("role") != "backup":
                    continue
                if backup.get("domain"):
                    domain = bare_domain(backup["domain"])
                    if expected == "CONTACT_LEFT" and domain not in past:
                        print(f"backup past finance {domain}")
                        body, meta = client.search_people(domain, employment="past", limit=PAST_LIMIT)
                        print(f"  credits {meta['credits']}")
                        past[domain] = body
                        person_id = first_leaver_id(body.get("profiles") or [], domain, row_name(candidates, domain))
                        if person_id is not None:
                            enriched, meta = client.enrich_person(person_id)
                            print(f"  credits {meta['credits']}")
                            past[domain]["enrich_left"] = enrich_shows_left(enriched, domain)
                    if expected in {"CONTACT_LEFT", "CARD_ISSUE"} and domain not in current:
                        print(f"backup current finance {domain}")
                        body, meta = client.search_people(domain, employment="current", limit=CURRENT_LIMIT)
                        print(f"  credits {meta['credits']}")
                        current[domain] = body
                    if expected in {"DEAD", "ACQUIRED"}:
                        search_news(backup)
                    remember_people(domain)
                elif expected == "UNVERIFIABLE":
                    print(f"backup identify {backup['name']}")
                    body, meta = client.identify_company(name=backup["name"])
                    print(f"  credits {meta['credits']}")
                    indexed = index_items(body)
                    item = indexed.get(backup["name"].lower()) or {}
                    facts[backup["name"].lower()] = {"matches": len(item.get("matches") or [])}
                results.append(judge_row(backup, facts, people, news))
    except (CrustdataError, CreditCapReached) as exc:
        print(f"Backup stopped: {exc}")
    finally:
        client.close()
    text = format_report(results, ledger.spent("seed"))
    report = ROOT / "seed" / "report.md"
    report.write_text(text + "\n")
    print(text)
    print(f"Wrote {report.relative_to(ROOT)}")


def load_saved_bundle() -> tuple[dict, dict, dict, dict, dict]:
    """Read enrich, past search, current search, news titles, and name identify. No network."""
    enrich, past, current = load_probe_index(ROOT / "saved")
    news: dict[str, str] = {}
    identify: dict = {}
    cache = ROOT / "saved" / "cache"
    if cache.is_dir():
        for path in cache.glob("*.json"):
            data = json.loads(path.read_text())
            req = data.get("request") or {}
            sent = req.get("body") or {}
            route = req.get("path")
            payload = data.get("body")
            if route == "/company/enrich":
                enrich.update(index_items(payload))
            elif route == "/company/identify":
                identify.update(index_items(payload))
            elif route == "/person/search":
                field = ""
                for condition in ((sent.get("filters") or {}).get("conditions") or []):
                    if str(condition.get("field") or "").endswith("company_website_domain"):
                        field = str(condition.get("field") or "")
                        domain = bare_domain(str(condition.get("value") or ""))
                        if ".past." in field:
                            past[domain] = payload
                        elif ".current." in field:
                            current[domain] = payload
            elif route == "/web/search/live" and isinstance(payload, dict):
                for line in titles_from(payload, limit=20):
                    title = line.split(" — ")[0]
                    low = title.lower()
                    if "convict" in low and any(word in low for word in ("shut", "wind", "clos")):
                        news["convictional.com"] = title
    apex_path = ROOT / "saved" / "company_identify_apex.json"
    if apex_path.is_file():
        identify.update(index_items(json.loads(apex_path.read_text())["body"]))
    return enrich, past, current, news, identify


def title_rank(title: str) -> int:
    """Lower is more senior. Unknown titles sort last. The policy list is the order."""
    low = title.lower()
    if "chief financial" in low or "cfo" in low:
        return 0
    if "finance" in low and ("vp" in low or "vice president" in low):
        return 1
    if "head of finance" in low:
        return 2
    if "controller" in low:
        return 3
    if "manager" in low and ("finance" in low or "fp&a" in low):
        return 4
    if "accounts payable" in low or "accounts receivable" in low:
        return 5
    if "finance" in low:
        return 6
    return 7


def _jobs(profile: dict, side: str) -> list[dict]:
    jobs = ((profile.get("experience") or {}).get("employment_details") or {}).get(side) or []
    return [job for job in jobs if isinstance(job, dict)]


def pick_contact(profiles: list | None, domain: str, name: str, *, left: bool) -> dict | None:
    """The billing contact. A leaver comes from past finance search. A current owner from current search."""
    best: tuple[int, dict] | None = None
    side = "past" if left else "current"
    for profile in profiles or []:
        if not isinstance(profile, dict):
            continue
        if left and not person_left(profile, domain, name):
            continue
        if not left and not person_at(profile, domain, name):
            continue
        matched = [job for job in _jobs(profile, side) if job_is_company(job, domain, name)]
        if not matched:
            continue
        title = min((str(job.get("title") or "") for job in matched), key=title_rank)
        person_id = profile.get("crustdata_person_id")
        person_name = str(((profile.get("basic_profile") or {}).get("name")) or "").strip()
        if person_id is None or not person_name:
            continue
        chosen = {
            "contact_name": person_name,
            "contact_title": title,
            "contact_person_ref": str(person_id),
        }
        rank = title_rank(title)
        if best is None or rank < best[0]:
            best = (rank, chosen)
    return None if best is None else best[1]


def _company_id(item: dict | None) -> str | None:
    if not isinstance(item, dict):
        return None
    matches = item.get("matches") or []
    if len(matches) != 1 or not isinstance(matches[0], dict):
        return None
    data = matches[0].get("company_data") if isinstance(matches[0].get("company_data"), dict) else {}
    raw = data.get("crustdata_company_id")
    if raw is None and isinstance(data.get("basic_info"), dict):
        raw = data["basic_info"].get("crustdata_company_id")
    return None if raw is None else str(raw)


NEEDS_CONTACT = {"CONTACT_LEFT", "CARD_ISSUE", "DISTRESS", "ACQUIRED"}


def judged_from_saved() -> list[dict]:
    candidates = load_candidates()
    enrich, past, current, news, identify = load_saved_bundle()
    facts = {}
    for domain in unique_domains(candidates):
        item = enrich.get(domain)
        facts[domain] = company_facts(item) if isinstance(item, dict) else {"matches": 0, "status": None, "growth": None, "acquired": False}
    for name in names_only(candidates):
        item = identify.get(name.lower()) or {}
        facts[name.lower()] = {"matches": len(item.get("matches") or [])}
    people = {}
    for domain in unique_domains(candidates):
        called = row_name(candidates, domain)
        past_body = past.get(domain) or {}
        current_body = current.get(domain) or {}
        profiles = past_body.get("profiles") if isinstance(past_body, dict) else None
        currents = current_body.get("profiles") if isinstance(current_body, dict) else None
        leaver = any(person_left(profile, domain, called) for profile in profiles) if isinstance(profiles, list) else None
        owner = any(person_at(profile, domain, called) for profile in currents) if isinstance(currents, list) else None
        people[domain] = {"leaver": leaver, "finance_owner": owner}
    results = [judge_row(row, facts, people, news) for row in candidates if row.get("role") == "primary"]
    for expected, wanted in NEED.items():
        got = sum(1 for row in results if row["expected"] == expected and row["status"] == "PASS")
        if got >= wanted:
            continue
        for backup in candidates:
            if backup.get("expected") == expected and backup.get("role") == "backup":
                results.append(judge_row(backup, facts, people, news))
    return results


def customer_records() -> list[dict]:
    """One pretend customer per passing primary. Names stay in the private file."""
    enrich, past, current, _, _ = load_saved_bundle()
    records = []
    number = 0
    for row in judged_from_saved():
        if row.get("role") != "primary" or row.get("status") != "PASS":
            continue
        number += 1
        domain = bare_domain(row["domain"]) if row.get("domain") else ""
        contact = None
        if row["expected"] == "CONTACT_LEFT":
            body = past.get(domain) or {}
            contact = pick_contact(body.get("profiles"), domain, row["name"], left=True)
        elif row["expected"] in NEEDS_CONTACT:
            body = current.get(domain) or {}
            contact = pick_contact(body.get("profiles"), domain, row["name"], left=False)
        if row["expected"] in NEEDS_CONTACT and contact is None:
            raise SystemExit(f"No finance contact for {row['name']} {row['expected']}. The customer file was not written.")
        records.append({
            "customer_id": f"C{number:02d}",
            "company_name": row["name"],
            "company_domain": domain,
            "crustdata_company_id": _company_id(enrich.get(domain)) if domain else None,
            "contact_name": None if contact is None else contact["contact_name"],
            "contact_title": None if contact is None else contact["contact_title"],
            "contact_person_ref": None if contact is None else contact["contact_person_ref"],
            "mrr_cents": int(row["mrr_usd"]) * 100,
            "expected_case_type": row["expected"],
            "source": "seed",
            "allowlist": [],
        })
    return records


def _profile_by_id(store: dict, person_ref: str) -> tuple[str, dict] | None:
    for domain, body in store.items():
        for profile in (body or {}).get("profiles") or []:
            if str(profile.get("crustdata_person_id")) == str(person_ref):
                return domain, profile
    return None


def _confidence(item: dict | None) -> float | None:
    if not isinstance(item, dict):
        return None
    scores = []
    for match in item.get("matches") or []:
        if isinstance(match, dict) and isinstance(match.get("confidence_score"), (int, float)):
            scores.append(float(match["confidence_score"]))
    if not scores:
        return None
    return scores[0]


def evidence_for(customer: dict) -> tuple[list[dict], dict]:
    """Facts for one customer from saved responses. No names, no network."""
    enrich, past, current, news, identify = load_saved_bundle()
    domain = bare_domain(customer.get("company_domain") or "")
    name = str(customer.get("company_name") or "")
    signals: list[dict] = []

    def add(signal_id: str, field: str, value) -> None:
        signals.append({"signal_id": signal_id, "field": field, "value": value})

    if not domain:
        item = identify.get(name.lower()) or {}
        matches = item.get("matches") or []
        return signals, {"match_count": len(matches), "confidence": _confidence(item)}

    item = enrich.get(domain)
    facts = company_facts(item) if isinstance(item, dict) else {"matches": 0, "status": None, "growth": None, "acquired": False}
    if facts.get("status") is not None:
        add("S-status", "company.status", facts["status"])
    if facts.get("growth") is not None:
        add("S-growth", "company.growth_6m", facts["growth"])
    add("S-acquired", "company.acquired", bool(facts.get("acquired")))
    title = str(news.get(domain) or "")
    if name.lower() in title.lower() and any(word in title.lower() for word in ("shut", "wind", "clos")):
        add("S-news", "news.event", "shutdown")

    ref = customer.get("contact_person_ref")
    if ref:
        found = _profile_by_id(past, ref) or _profile_by_id(current, ref)
        if found is not None:
            _, profile = found
            add("S-left", "contact.left", person_left(profile, domain, name))
    currents = (current.get(domain) or {}).get("profiles") if isinstance(current.get(domain), dict) else None
    if isinstance(currents, list):
        add("S-owner", "finance_owner.present", any(person_at(profile, domain, name) for profile in currents if isinstance(profile, dict)))

    ident = identify.get(domain) or {}
    return signals, {"match_count": int(facts.get("matches") or 0), "confidence": _confidence(ident)}


def write_customers() -> Path:
    records = customer_records()
    if len(records) != sum(NEED.values()):
        raise SystemExit(f"Expected {sum(NEED.values())} passing primaries, got {len(records)}.")
    target = ROOT / "saved" / "private" / "customers.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(records, indent=2) + "\n")
    for row in records:
        print(f"{row['customer_id']} {row['company_name']:14} {row['expected_case_type']:14} {row['contact_title'] or 'no contact on file'}")
    print(f"Wrote {target.relative_to(ROOT)} ({len(records)} customers). Not committed.")
    return target


def write_from_cache() -> None:
    """Rewrite the report from saved responses. Does not call Crustdata."""
    results = judged_from_saved()
    from app.credits import Ledger
    spent = Ledger(ROOT / "saved" / "credit_ledger.jsonl", bucket_name="seed").spent("seed")
    text = format_report(results, spent)
    report = ROOT / "seed" / "report.md"
    report.write_text(text + "\n")
    print(text)


def main() -> None:
    if "--report" in sys.argv:
        write_from_cache()
        return
    if "--customers" in sys.argv:
        write_customers()
        return
    if "--run" in sys.argv:
        run()
        return
    client = Crustdata(
        mode="saved",
        ledger=Ledger(ROOT / "saved" / "credit_ledger.jsonl", bucket_name="seed", hard_cap=3000),
    )
    candidates = load_candidates()
    rows = plan(candidates, client)
    require_under_cap(rows)
    print(format_plan(candidates, rows))


if __name__ == "__main__":
    main()
