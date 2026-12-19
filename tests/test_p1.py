import json
from pathlib import Path

import httpx
import pytest

from app.config import ROOT
from app.credits import CreditCapReached, Ledger
from app.crustdata import (
    Crustdata,
    CrustdataError,
    SavedResponseMissing,
    employer_domain,
    six_month_growth_fraction,
)

PRICE_FILE = {
    "status": 200,
    "credits_header": None,
    "headers": {},
    "body": {
        "endpoints": [
            {"path": "/company/identify", "base_credits": 0.2},
            {
                "path": "/company/enrich",
                "base_credits": 2.0,
                "premium_fields": [
                    {"field": "technographics", "credits": 2.0},
                    {"field": "social_posts", "credits": 5.0},
                ],
            },
            {"path": "/person/enrich", "base_credits": 1.0},
            {
                "path": "/person/search",
                "base_credits": 0.03,
                "premium_fields": [{"field": "experience", "credits": 0.1}],
                "premium_filters": [{"field": "experience", "credits": 0.1}],
            },
            {"path": "/web/search/live", "base_credits": 1.0},
        ]
    },
}


class Clock:
    def __init__(self) -> None:
        self.t = 0.0
        self.slept: list[float] = []

    def now(self) -> float:
        return self.t

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.t += seconds


def _client(tmp_path: Path, **kwargs) -> Crustdata:
    ledger = kwargs.pop("ledger", None) or Ledger(
        tmp_path / "ledger.jsonl",
        bucket_name="dev",
        hard_cap=3000,
    )
    probe = kwargs.pop("probe_dir", None) or tmp_path / "probe"
    probe.mkdir(parents=True, exist_ok=True)
    if not (probe / "account_endpoints.json").is_file():
        (probe / "account_endpoints.json").write_text(json.dumps(PRICE_FILE))
    return Crustdata(
        key="test",
        mode=kwargs.pop("mode", "saved"),
        ledger=ledger,
        cache_dir=kwargs.pop("cache_dir", None) or tmp_path / "cache",
        probe_dir=probe,
        now=kwargs.pop("now", None),
        sleep=kwargs.pop("sleep", None),
        transport=kwargs.pop("transport", None),
    )


def test_saved_mode_never_opens_a_connection(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*args, **kwargs):
        raise AssertionError("saved mode opened a connection")

    monkeypatch.setattr(httpx, "Client", boom)
    client = _client(tmp_path, mode="saved")
    with pytest.raises(SavedResponseMissing):
        client.identify_company(domain="missing.example")


def test_saved_mode_refuses_a_refresh(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*args, **kwargs):
        raise AssertionError("refresh opened a connection")

    monkeypatch.setattr(httpx, "Client", boom)
    client = _client(tmp_path, mode="saved")
    with pytest.raises(CrustdataError) as raised:
        client.identify_company(domain="retool.com", fresh=True)
    assert "network" in raised.value.message


def test_saved_mode_parses_a_cached_identify(tmp_path: Path) -> None:
    client = _client(tmp_path, mode="live", transport=httpx.MockTransport(_ok([{"matches": [{"confidence_score": 1.0}]}], "0.2")))
    clock = Clock()
    client.now = clock.now
    client.sleep = clock.sleep
    first, meta = client.identify_company(domain="retool.com")
    second, again = client.identify_company(domain="retool.com")
    client.close()
    assert len(first[0]["matches"]) == 1
    assert meta["credits"] == 0.2
    assert meta["from_cache"] is False
    assert again["credits"] == 0.0
    assert again["from_cache"] is True
    assert second[0]["matches"][0]["confidence_score"] == 1.0
    assert client.ledger.spent() == 0.2


def test_cap_refuses_before_the_request(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*args, **kwargs):
        raise AssertionError("cap check let a request through")

    monkeypatch.setattr(httpx, "Client", boom)
    ledger = Ledger(tmp_path / "ledger.jsonl", bucket_name="dev", hard_cap=0.1)
    client = _client(tmp_path, mode="live", ledger=ledger)
    with pytest.raises(CreditCapReached) as raised:
        client.identify_company(domain="retool.com")
    assert raised.value.bucket == "hard"
    assert raised.value.cap == 0.1


def test_bucket_cap_is_separate_from_the_hard_cap(tmp_path: Path) -> None:
    ledger = Ledger(tmp_path / "ledger.jsonl", bucket_name="explore", hard_cap=3000)
    ledger.record("/company/identify", 49.9)
    client = _client(tmp_path, mode="saved", ledger=ledger)
    client.mode = "live"
    client.transport = httpx.MockTransport(_ok([{"matches": []}], "0.2"))
    with pytest.raises(CreditCapReached) as raised:
        client.identify_company(domain="retool.com")
    assert raised.value.bucket == "explore"
    client.close()


def test_estimate_uses_limit_not_the_unknown_result_count(tmp_path: Path) -> None:
    client = _client(tmp_path)
    body = client.person_search_body("retool.com", "current", 5)
    assert client.estimate("/person/search", body) == pytest.approx(1.15)
    assert client.estimate("/company/identify", {"domains": ["retool.com"]}) == pytest.approx(0.2)
    assert client.estimate("/company/enrich", {"domains": ["retool.com", "linear.app"], "fields": ["basic_info"]}) == pytest.approx(4.0)


def test_enrich_refuses_addon_fields(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*args, **kwargs):
        raise AssertionError("addon field was requested")

    monkeypatch.setattr(httpx, "Client", boom)
    client = _client(tmp_path, mode="live")
    with pytest.raises(CrustdataError) as raised:
        client.enrich_companies(domains=["retool.com"], fields=["basic_info", "technographics"])
    assert "technographics" in raised.value.message


def test_retry_stops_on_a_normal_4xx(tmp_path: Path) -> None:
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(400, json={"message": "bad request"})

    clock = Clock()
    client = _client(tmp_path, mode="live", transport=httpx.MockTransport(handler), now=clock.now, sleep=clock.sleep)
    with pytest.raises(CrustdataError) as raised:
        client.identify_company(domain="retool.com")
    client.close()
    assert raised.value.status == 400
    assert calls["n"] == 1


def test_retry_429_then_success(tmp_path: Path) -> None:
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(429, headers={"retry-after": "0"}, json={"message": "slow"})
        return httpx.Response(200, headers={"x-credits-used": "0.2"}, json=[{"matches": []}])

    clock = Clock()
    client = _client(tmp_path, mode="live", transport=httpx.MockTransport(handler), now=clock.now, sleep=clock.sleep)
    data, meta = client.identify_company(domain="retool.com")
    client.close()
    assert calls["n"] == 2
    assert meta["credits"] == 0.2
    assert data[0]["matches"] == []
    assert 0.0 in clock.slept


def test_server_errors_retry_three_times(tmp_path: Path) -> None:
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(503, json={"message": "down"})

    clock = Clock()
    client = _client(tmp_path, mode="live", transport=httpx.MockTransport(handler), now=clock.now, sleep=clock.sleep)
    with pytest.raises(CrustdataError):
        client.identify_company(domain="retool.com")
    client.close()
    assert calls["n"] == 4
    assert clock.slept == [1.0, 2.0, 4.0]


def test_same_endpoint_waits_thirteen_seconds(tmp_path: Path) -> None:
    clock = Clock()
    client = _client(
        tmp_path,
        mode="live",
        transport=httpx.MockTransport(_ok([{"matches": []}], "0.2")),
        now=clock.now,
        sleep=clock.sleep,
    )
    client.identify_company(domain="retool.com")
    client.identify_company(domain="linear.app")
    client.close()
    assert clock.slept == [13.0]


def test_jobs_and_watch_are_not_sent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*args, **kwargs):
        raise AssertionError("unconfirmed endpoint was called")

    monkeypatch.setattr(httpx, "Client", boom)
    client = _client(tmp_path, mode="live")
    with pytest.raises(CrustdataError):
        client.search_jobs(1)
    with pytest.raises(CrustdataError):
        client.watch_person("x")


def test_saved_probe_files_parse(tmp_path: Path) -> None:
    probe = ROOT / "saved"
    if not (probe / "company_identify_retool.json").is_file():
        pytest.skip("probe files are local")
    client = _client(tmp_path, mode="saved", probe_dir=probe)
    client.seed_probe()
    identified, meta = client.identify_company(domain="retool.com")
    assert meta["credits"] == 0.0
    assert meta["from_cache"] is True
    assert len(identified[0]["matches"]) == 1
    assert identified[0]["matches"][0]["confidence_score"] == 1.0

    apex, _ = client.identify_company(name="Apex")
    assert len(apex[0]["matches"]) == 25

    enriched, _ = client.enrich_companies(domains=["retool.com", "linear.app"])
    fractions = []
    for item in enriched:
        company = item["matches"][0]["company_data"]
        fractions.append((item["matched_on"], six_month_growth_fraction(company), company["basic_info"]["status"]))
    by_domain = {domain: (fraction, status) for domain, fraction, status in fractions}
    assert by_domain["retool.com"][1] == "active"
    assert by_domain["linear.app"][1] == "active"
    assert by_domain["retool.com"][0] == pytest.approx(-0.0293398533007335)
    assert by_domain["linear.app"][0] < -0.15
    assert by_domain["retool.com"][0] > -0.15

    people, _ = client.search_people("retool.com", employment="current", limit=5)
    assert people["total_count"] == 3
    domains = set()
    for profile in people["profiles"]:
        for job in profile["experience"]["employment_details"]["current"]:
            domains.add(employer_domain(job))
    assert "retool.com" in domains
    assert "company_website_domain" not in people["profiles"][0]["experience"]["employment_details"]["current"][0]


def _ok(body, credits: str):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"x-credits-used": credits}, json=body)

    return handler
