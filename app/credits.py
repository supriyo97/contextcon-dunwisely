"""Credit caps and the append-only spend ledger.

Every live Crustdata call checks here before it hits the network.
A cache hit records nothing. Saved mode never reaches this guard.
"""

from __future__ import annotations

import json
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator


BUCKET_CAPS = {
    "explore": 50.0,
    "seed": 400.0,
    "dev": 300.0,
    "rehearsal": 300.0,
    "stage": 200.0,
}


class CreditCapReached(Exception):
    def __init__(self, bucket: str, spent: float, cap: float) -> None:
        self.bucket = bucket
        self.spent = spent
        self.cap = cap
        super().__init__(
            f"Credit cap reached for {bucket}: spent {spent} + this call would pass {cap}. No request was sent."
        )


@dataclass
class Charge:
    used: float = 0.0
    record: bool = False


class Ledger:
    def __init__(
        self,
        path: Path,
        *,
        bucket_name: str = "dev",
        hard_cap: float = 3000.0,
        tremor_cap: float = 7000.0,
        tremor_enabled: bool = False,
    ) -> None:
        self.path = path
        self.bucket_name = bucket_name
        self.hard_cap = hard_cap
        self.tremor_cap = tremor_cap
        self.tremor_enabled = tremor_enabled
        if bucket_name not in BUCKET_CAPS and bucket_name != "tremor":
            raise ValueError(f"Unknown credit bucket {bucket_name}.")

    def cap_for(self, name: str) -> float:
        if name == "tremor":
            return self.tremor_cap
        return BUCKET_CAPS[name]

    def spent(self, bucket: str | None = None) -> float:
        total = 0.0
        for row in self._rows():
            if bucket is None:
                if row["bucket"] == "tremor":
                    continue
            elif row["bucket"] != bucket:
                continue
            total += float(row["credits"])
        return round(total, 4)

    def check(self, estimate: float) -> None:
        name = self.bucket_name
        if name == "tremor" and not self.tremor_enabled:
            raise CreditCapReached("tremor", self.spent("tremor"), 0.0)
        bucket_spent = self.spent(name)
        bucket_cap = self.cap_for(name)
        if bucket_spent + estimate > bucket_cap:
            raise CreditCapReached(name, bucket_spent, bucket_cap)
        if name != "tremor":
            hard_spent = self.spent()
            if hard_spent + estimate > self.hard_cap:
                raise CreditCapReached("hard", hard_spent, self.hard_cap)

    @contextmanager
    def guard(self, endpoint: str, estimate: float, case_id: str | None = None) -> Iterator[Charge]:
        self.check(estimate)
        charge = Charge()
        try:
            yield charge
        finally:
            if charge.record:
                self.record(endpoint, charge.used, case_id)

    @contextmanager
    def bucket(self, name: str) -> Iterator[None]:
        if name != "tremor" and name not in BUCKET_CAPS:
            raise ValueError(f"Unknown credit bucket {name}.")
        previous = self.bucket_name
        self.bucket_name = name
        try:
            yield
        finally:
            self.bucket_name = previous

    def record(self, endpoint: str, credits: float, case_id: str | None = None) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        row = {
            "endpoint": endpoint,
            "bucket": self.bucket_name,
            "credits": round(float(credits), 4),
            "case_id": case_id,
            "time": datetime.now(timezone.utc).isoformat(),
        }
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row) + "\n")

    def report(self) -> dict:
        by_bucket: dict[str, float] = {}
        by_endpoint: dict[str, float] = {}
        for row in self._rows():
            by_bucket[row["bucket"]] = round(by_bucket.get(row["bucket"], 0.0) + float(row["credits"]), 4)
            by_endpoint[row["endpoint"]] = round(
                by_endpoint.get(row["endpoint"], 0.0) + float(row["credits"]), 4
            )
        return {
            "by_bucket": by_bucket,
            "by_endpoint": by_endpoint,
            "core_total": self.spent(),
            "hard_cap": self.hard_cap,
        }

    def _rows(self) -> list[dict]:
        if not self.path.is_file():
            return []
        rows = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rows.append(json.loads(line))
        return rows


def format_report(report: dict) -> str:
    lines = ["Credits"]
    buckets = report["by_bucket"] or {"(none)": 0.0}
    for name, credits in buckets.items():
        lines.append(f"  {name}: {credits}")
    lines.append("Endpoints")
    endpoints = report["by_endpoint"] or {"(none)": 0.0}
    for name, credits in endpoints.items():
        lines.append(f"  {name}: {credits}")
    lines.append(f"Core total {report['core_total']} / hard cap {report['hard_cap']}")
    return "\n".join(lines)


def main() -> None:
    from app.config import ROOT, load_config

    cfg = load_config()
    ledger = Ledger(
        ROOT / "saved" / "credit_ledger.jsonl",
        bucket_name=cfg["bucket"],
        hard_cap=cfg["hard_cap"],
        tremor_cap=cfg["tremor_cap"],
        tremor_enabled=cfg["tremor_enabled"],
    )
    print(format_report(ledger.report()))


if __name__ == "__main__":
    main()
