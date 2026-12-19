"""The only module that talks to Crustdata.

Order on every call: cache, estimate, cap check, request, save, record the header.
Saved mode returns a saved body or raises. It does not open a connection.
"""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Callable

import httpx

from app.config import ROOT
from app.credits import Ledger

BASE = "https://api.crustdata.com"
PERSON_FIELDS = ["crustdata_person_id", "basic_profile", "experience"]
ENRICH_FIELDS = ["basic_info", "headcount", "funding", "news"]
FORBIDDEN_ENRICH = {"technographics", "social_posts"}
FIVE_PER_MIN = {
    "/company/identify",
    "/company/enrich",
    "/person/search",
    "/person/enrich",
    "/job/search",
}
TEN_PER_MIN = {"/web/search/live"}
# 60/5 is 12 seconds. One extra second keeps a retry from landing on the same minute boundary.
PAUSE_5 = 13.0
PAUSE_10 = 7.0

# Used only when saved/account_endpoints.json is not on disk.
# Person search is the measured all-in price (base 0.03 + experience field 0.1 + experience filter 0.1).
FALLBACK_EACH = {
    "/company/identify": 0.2,
    "/company/enrich": 2.0,
    "/person/enrich": 1.0,
    "/person/search": 0.23,
    "/web/search/live": 1.0,
    "/account/endpoints": 0.0,
}


class CrustdataError(Exception):
    def __init__(self, status: int, endpoint: str, message: str) -> None:
        self.status = status
        self.endpoint = endpoint
        self.message = message
        super().__init__(f"{endpoint} returned {status}: {message}")


class SavedResponseMissing(CrustdataError):
    def __init__(self, endpoint: str) -> None:
        super().__init__(
            0,
            endpoint,
            "No saved response for this request. Saved mode does not call the network.",
        )


def bare_domain(value: str) -> str:
    text = value.strip().lower()
    for prefix in ("https://", "http://"):
        if text.startswith(prefix):
            text = text[len(prefix):]
    text = text.split("/")[0]
    if text.startswith("www."):
        text = text[4:]
    return text


def employer_domain(job: dict) -> str | None:
    """Bare domain for one job row.

    Person enrich has company_website_domain. Person search does not.
    Search has company_website, a full URL. Seen 19 Dec on the Retool calls.
    """
    raw = job.get("company_website_domain")
    if isinstance(raw, str) and raw.strip():
        return bare_domain(raw)
    site = job.get("company_website")
    if isinstance(site, str) and site.strip():
        return bare_domain(site)
    return None


def six_month_growth_fraction(company_data: dict) -> float | None:
    """headcount.growth_percent.six_months is a percent. The rule compares a fraction."""
    headcount = company_data.get("headcount")
    if not isinstance(headcount, dict):
        return None
    growth = headcount.get("growth_percent")
    if not isinstance(growth, dict) or growth.get("six_months") is None:
        return None
    return float(growth["six_months"]) / 100.0


def _cache_key(method: str, path: str, body: dict | None) -> str:
    payload = json.dumps(
        {"method": method, "path": path, "body": body},
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode()).hexdigest()


def _header_credits(headers: httpx.Headers) -> float | None:
    raw = headers.get("x-credits-used")
    if raw is None or raw == "":
        return None
    return float(raw)


class Crustdata:
    def __init__(
        self,
        *,
        key: str = "",
        version: str = "2025-11-01",
        mode: str = "saved",
        ledger: Ledger | None = None,
        cache_dir: Path | None = None,
        probe_dir: Path | None = None,
        transport: httpx.BaseTransport | None = None,
        now: Callable[[], float] | None = None,
        sleep: Callable[[float], None] | None = None,
    ) -> None:
        self.key = key
        self.version = version
        self.mode = mode
        self.ledger = ledger or Ledger(ROOT / "saved" / "credit_ledger.jsonl")
        self.cache_dir = cache_dir or (ROOT / "saved" / "cache")
        self.probe_dir = probe_dir or (ROOT / "saved")
        self.transport = transport
        self.now = now or time.monotonic
        self.sleep = sleep or time.sleep
        self._last: dict[str, float] = {}
        self._http: httpx.Client | None = None
        self._prices: dict[str, dict] | None = None

    def account_endpoints(self, fresh: bool = False) -> tuple[dict, dict]:
        return self._call("GET", "/account/endpoints", None, fresh=fresh)

    def identify_company(self, domain: str | None = None, name: str | None = None, fresh: bool = False) -> tuple[list, dict]:
        if domain is not None and name is None:
            body = {"domains": [bare_domain(domain)]}
        elif name is not None and domain is None:
            body = {"names": [name]}
        else:
            raise CrustdataError(0, "/company/identify", "Send a domain or a name, not both and not neither.")
        return self._call("POST", "/company/identify", body, fresh=fresh)

    def identify_domains(self, domains: list[str], fresh: bool = False) -> tuple[list, dict]:
        cleaned = [bare_domain(domain) for domain in domains]
        if not cleaned or len(cleaned) > 25:
            raise CrustdataError(0, "/company/identify", "Send between 1 and 25 domains.")
        return self._call("POST", "/company/identify", {"domains": cleaned}, fresh=fresh)

    def enrich_companies(
        self,
        domains: list[str] | None = None,
        ids: list[int] | None = None,
        fields: list[str] | None = None,
        fresh: bool = False,
    ) -> tuple[list, dict]:
        if (domains is None) == (ids is None):
            raise CrustdataError(0, "/company/enrich", "Send domains or company ids, not both and not neither.")
        chosen = list(fields or ENRICH_FIELDS)
        blocked = FORBIDDEN_ENRICH.intersection(chosen)
        if blocked:
            names = ", ".join(sorted(blocked))
            raise CrustdataError(0, "/company/enrich", f"Do not request {names}. Those fields add credits and we do not use them.")
        if domains is not None:
            body: dict = {"domains": [bare_domain(item) for item in domains], "fields": chosen}
        else:
            body = {"crustdata_company_ids": list(ids or []), "fields": chosen}
        count = len(body.get("domains") or body.get("crustdata_company_ids") or [])
        if count < 1 or count > 25:
            raise CrustdataError(0, "/company/enrich", "Send between 1 and 25 companies.")
        return self._call("POST", "/company/enrich", body, fresh=fresh)

    def search_people(
        self,
        domain: str,
        employment: str = "current",
        limit: int = 10,
        fresh: bool = False,
    ) -> tuple[dict, dict]:
        if employment not in {"current", "past"}:
            raise CrustdataError(0, "/person/search", "employment must be current or past.")
        if limit < 1 or limit > 25:
            raise CrustdataError(0, "/person/search", "limit must be from 1 to 25.")
        return self._call("POST", "/person/search", self.person_search_body(domain, employment, limit), fresh=fresh)

    def person_search_body(self, domain: str, employment: str, limit: int) -> dict:
        prefix = f"experience.employment_details.{employment}"
        return {
            "filters": {
                "op": "and",
                "conditions": [
                    {"field": f"{prefix}.company_website_domain", "type": "=", "value": bare_domain(domain)},
                    {"field": f"{prefix}.function_category", "type": "=", "value": "Finance"},
                ],
            },
            "limit": limit,
            "fields": list(PERSON_FIELDS),
        }

    def enrich_person(self, ref: int, fields: list[str] | None = None, fresh: bool = False) -> tuple[list, dict]:
        chosen = list(fields or ["basic_profile", "experience"])
        for name in chosen:
            if name.startswith("contact"):
                raise CrustdataError(0, "/person/enrich", "Do not request contact fields. They return emails and phone numbers.")
        body = {"crustdata_person_ids": [int(ref)], "fields": chosen}
        return self._call("POST", "/person/enrich", body, fresh=fresh)

    def search_jobs(self, company_id: int, limit: int = 20, fresh: bool = False) -> tuple[dict, dict]:
        del company_id, limit, fresh
        raise CrustdataError(0, "/job/search", "No checked request body yet. This call is not sent.")

    def web_search(self, query: str, limit: int = 10, fresh: bool = False) -> tuple[dict, dict]:
        # Docs: the body uses query and page. limit is not the parameter name. One page costs 1 credit.
        del limit
        body = {"query": query, "page": 1}
        return self._call("POST", "/web/search/live", body, fresh=fresh)

    def watch_person(self, person_ref: str, fresh: bool = False) -> tuple[dict, dict]:
        del person_ref, fresh
        raise CrustdataError(0, "/watch/person", "Watch is not used. Tremor is off.")

    def estimate(self, path: str, body: dict | None) -> float:
        prices = self._endpoint_prices()
        record = prices.get(path)
        if path == "/account/endpoints":
            return 0.0
        if path == "/company/identify":
            each = _base(record, path)
            count = len((body or {}).get("domains") or (body or {}).get("names") or [])
            return round(each * max(count, 1), 4)
        if path == "/company/enrich":
            each = _base(record, path)
            count = len((body or {}).get("domains") or (body or {}).get("crustdata_company_ids") or [])
            extra = 0.0
            if record:
                premium = {row["field"]: float(row["credits"]) for row in record.get("premium_fields") or []}
                for name in (body or {}).get("fields") or []:
                    extra += premium.get(name, 0.0)
            return round((each + extra) * max(count, 1), 4)
        if path == "/person/enrich":
            each = _base(record, path)
            count = len((body or {}).get("crustdata_person_ids") or [])
            return round(each * max(count, 1), 4)
        if path == "/person/search":
            each = _person_search_each(record) if record else FALLBACK_EACH[path]
            limit = int((body or {}).get("limit") or 1)
            return round(each * limit, 4)
        if path == "/web/search/live":
            return _base(record, path)
        return _base(record, path)

    def seed_probe(self) -> None:
        """Index the P0 files under the cache keys this client will look up."""
        mapping = [
            ("GET", "/account/endpoints", None, self.probe_dir / "account_endpoints.json"),
            ("POST", "/company/identify", {"domains": ["retool.com"]}, self.probe_dir / "company_identify_retool.json"),
            ("POST", "/company/identify", {"names": ["Apex"]}, self.probe_dir / "company_identify_apex.json"),
            (
                "POST",
                "/company/enrich",
                {"domains": ["retool.com", "linear.app"], "fields": list(ENRICH_FIELDS)},
                self.probe_dir / "company_enrich.json",
            ),
            ("POST", "/person/search", self.person_search_body("retool.com", "current", 5), self.probe_dir / "private" / "person_search_current.json"),
            ("POST", "/person/search", self.person_search_body("retool.com", "past", 5), self.probe_dir / "private" / "person_search_past.json"),
        ]
        for method, path, body, source in mapping:
            self._copy_probe(method, path, body, source)
        current = self.probe_dir / "private" / "person_search_current.json"
        enrich = self.probe_dir / "private" / "person_enrich.json"
        if current.is_file() and enrich.is_file():
            person_id = _first_person_id(json.loads(current.read_text())["body"])
            if person_id is not None:
                body = {"crustdata_person_ids": [person_id], "fields": ["basic_profile", "experience"]}
                self._copy_probe("POST", "/person/enrich", body, enrich)

    def _copy_probe(self, method: str, path: str, body: dict | None, source: Path) -> None:
        if not source.is_file():
            return
        dest = self._cache_path(method, path, body)
        if dest.is_file():
            return
        saved = json.loads(source.read_text())
        saved["request"] = {"method": method, "path": path, "body": body}
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(json.dumps(saved) + "\n")

    def _call(self, method: str, path: str, body: dict | None, fresh: bool) -> tuple:
        cached = self._read_cache(method, path, body)
        if cached is not None and not fresh:
            return cached["body"], {
                "credits": 0.0,
                "from_cache": True,
                "saved_path": str(self._cache_path(method, path, body)),
            }
        if self.mode == "saved":
            if fresh:
                raise CrustdataError(0, path, "Saved mode cannot refresh. It would call the network.")
            raise SavedResponseMissing(path)
        estimate = self.estimate(path, body)
        saved_path = self._cache_path(method, path, body)
        with self.ledger.guard(path, estimate) as charge:
            response = self._send(method, path, body)
            header = _header_credits(response.headers)
            charge.used = 0.0 if header is None else header
            charge.record = True
            try:
                payload = response.json()
            except json.JSONDecodeError:
                payload = {"raw": response.text[:500]}
            if response.status_code != 200:
                raise CrustdataError(response.status_code, path, _error_message(payload))
            self._write_cache(saved_path, method, path, body, response.status_code, response.headers, payload)
        return payload, {"credits": charge.used, "from_cache": False, "saved_path": str(saved_path)}

    def _send(self, method: str, path: str, body: dict | None) -> httpx.Response:
        self._pace(path)
        response: httpx.Response | None = None
        for attempt in range(4):
            response = self._http_client().request(method, BASE + path, json=body)
            self._last[path] = self.now()
            if response.status_code != 429 and response.status_code < 500:
                return response
            if attempt == 3:
                return response
            retry_after = response.headers.get("retry-after")
            self.sleep(float(retry_after) if retry_after else float(2 ** attempt))
        assert response is not None
        return response

    def _pace(self, path: str) -> None:
        interval = PAUSE_5 if path in FIVE_PER_MIN else PAUSE_10 if path in TEN_PER_MIN else 0.0
        last = self._last.get(path)
        if interval and last is not None:
            remain = interval - (self.now() - last)
            if remain > 0:
                self.sleep(remain)

    def close(self) -> None:
        if self._http is not None:
            self._http.close()
            self._http = None

    def _http_client(self) -> httpx.Client:
        if self.mode == "saved":
            raise CrustdataError(0, "", "Saved mode tried to open a connection.")
        if self._http is None:
            kwargs: dict = {
                "timeout": 120.0,
                "headers": {
                    "authorization": f"Bearer {self.key}",
                    "content-type": "application/json",
                    "x-api-version": self.version,
                },
            }
            if self.transport is not None:
                kwargs["transport"] = self.transport
            self._http = httpx.Client(**kwargs)
        return self._http

    def _endpoint_prices(self) -> dict[str, dict]:
        if self._prices is not None:
            return self._prices
        path = self.probe_dir / "account_endpoints.json"
        self._prices = {}
        if path.is_file():
            body = json.loads(path.read_text())["body"]
            self._prices = {row["path"]: row for row in body.get("endpoints") or []}
        return self._prices

    def _cache_path(self, method: str, path: str, body: dict | None) -> Path:
        return self.cache_dir / f"{_cache_key(method, path, body)}.json"

    def find_saved(self, path: str, match: Callable[[dict], bool]) -> tuple[object, dict] | None:
        """A saved response whose request matches. Reads the cache. Does not call."""
        if not self.cache_dir.is_dir():
            return None
        for file in sorted(self.cache_dir.glob("*.json")):
            try:
                data = json.loads(file.read_text())
            except json.JSONDecodeError:
                continue
            request = data.get("request") if isinstance(data.get("request"), dict) else {}
            if request.get("path") != path:
                continue
            sent = request.get("body") if isinstance(request.get("body"), dict) else {}
            if match(sent):
                return data.get("body"), {
                    "credits": 0.0,
                    "from_cache": True,
                    "saved_path": str(file),
                }
        return None

    def _read_cache(self, method: str, path: str, body: dict | None) -> dict | None:
        file = self._cache_path(method, path, body)
        if not file.is_file():
            return None
        return json.loads(file.read_text())

    def _write_cache(self, dest: Path, method: str, path: str, body, status: int, headers: httpx.Headers, payload) -> None:
        dest.parent.mkdir(parents=True, exist_ok=True)
        kept = {
            key: value
            for key, value in headers.items()
            if key.lower().startswith("x-") or key.lower() in {"retry-after", "content-type"}
        }
        dest.write_text(
            json.dumps(
                {
                    "status": status,
                    "credits_header": _header_credits(headers),
                    "headers": kept,
                    "body": payload,
                    "request": {"method": method, "path": path, "body": body},
                }
            )
            + "\n"
        )


def _base(record: dict | None, path: str) -> float:
    if record and record.get("base_credits") is not None:
        return float(record["base_credits"])
    return FALLBACK_EACH.get(path, 0.0)


def _person_search_each(record: dict) -> float:
    price = float(record.get("base_credits") or 0.0)
    fields = {row["field"]: float(row["credits"]) for row in record.get("premium_fields") or []}
    filters = {row["field"]: float(row["credits"]) for row in record.get("premium_filters") or []}
    price += fields.get("experience", 0.0)
    price += filters.get("experience", 0.0)
    return price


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


def _error_message(payload: object) -> str:
    if isinstance(payload, dict):
        for key in ("message", "detail", "error"):
            if key in payload:
                return str(payload[key])[:300]
    return "request failed"


def get_client() -> Crustdata:
    from app.config import load_config

    cfg = load_config()
    client = Crustdata(
        key=cfg["crustdata_key"],
        version=cfg["crustdata_version"],
        mode=cfg["data_mode"],
        ledger=Ledger(
            ROOT / "saved" / "credit_ledger.jsonl",
            bucket_name=cfg["bucket"],
            hard_cap=cfg["hard_cap"],
            tremor_cap=cfg["tremor_cap"],
            tremor_enabled=cfg["tremor_enabled"],
        ),
    )
    if cfg["data_mode"] == "saved":
        client.seed_probe()
    return client


def main() -> None:
    client = get_client()
    data, meta = client.identify_company(domain="retool.com")
    matches = data[0]["matches"] if isinstance(data, list) and data else []
    print(
        f"identify retool.com matches={len(matches)} credits={meta['credits']} from_cache={meta['from_cache']}"
    )


if __name__ == "__main__":
    main()
