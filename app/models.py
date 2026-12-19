"""Record shapes from CONTRACTS.md. No I/O except reading policy.yaml."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import yaml

from app.config import ROOT


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


def load_policy(path: Path | None = None) -> dict:
    file = ROOT / "policy.yaml" if path is None else path
    if not file.is_file():
        raise SystemExit(f"Missing {file}. The case budget is read from that file.")
    loaded = yaml.safe_load(file.read_text(encoding="utf-8"))
    if not isinstance(loaded, dict) or "budget" not in loaded:
        raise SystemExit(f"{file} has no budget block.")
    return loaded


def case_budget(mrr_cents: int, policy: dict) -> float:
    """Credits for one case. mrr_cents / 10000 is MRR in hundreds of dollars."""
    budget = policy["budget"]
    raw = float(budget["base"]) + float(budget["per_100_mrr"]) * (mrr_cents / 10000)
    return min(float(budget["max"]), max(float(budget["min"]), raw))


def priority(mrr_cents: int, p_distress: float | None) -> float:
    """Sort key. MRR is in dollars. A missing distress probability counts as 0.5."""
    p = 0.5 if p_distress is None else p_distress
    return (mrr_cents / 100) * (1 - p)


@dataclass
class Customer:
    customer_id: str
    company_name: str
    company_domain: str
    mrr_cents: int
    source: str
    crustdata_company_id: str | None = None
    contact_name: str | None = None
    contact_title: str | None = None
    contact_person_ref: str | None = None
    expected_case_type: str | None = None
    allowlist: list[str] = field(default_factory=list)


@dataclass
class PaymentFailedEvent:
    event_id: str
    customer_id: str
    amount_cents: int
    decline_code: str
    occurred_at: str
    source: str
    fresh: bool = False


@dataclass
class LedgerEntry:
    entry_id: str
    case_id: str
    at: str
    node: str
    summary: str
    detail: dict


@dataclass
class CreditEntry:
    id: str
    at: str
    endpoint: str
    bucket: str
    estimated: float
    actual: float
    from_cache: bool
    request_hash: str
    case_id: str | None = None
