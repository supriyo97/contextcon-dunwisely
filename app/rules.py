"""Case type from facts. No network, no model, no mail."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Decision:
    case_type: str
    rule_id: str
    reason: str
    signal_ids: list[str]
    needs_human: bool
    policy_version: int


def decide(signals: list, company: dict, tremor: dict | None, customer, policy: dict) -> Decision:
    """First matching rule wins. Missing evidence becomes unverifiable. This function never guesses."""
    version = int(policy["version"])
    by_field = {}
    for signal in signals:
        field = signal["field"] if isinstance(signal, dict) else signal.field
        if field not in by_field:
            by_field[field] = signal

    def value(field: str):
        signal = by_field.get(field)
        if signal is None:
            return None
        return signal["value"] if isinstance(signal, dict) else signal.value

    def ids(*fields: str) -> list[str]:
        found = []
        for field in fields:
            signal = by_field.get(field)
            if signal is not None:
                found.append(signal["signal_id"] if isinstance(signal, dict) else signal.signal_id)
        return found

    matches = int(company.get("match_count") or 0)
    confidence = company.get("confidence")
    cutoff = float(policy["identify_min_confidence"])
    weak_match = matches != 1 or confidence is None or float(confidence) < cutoff
    if weak_match:
        if matches > 1:
            reason = f"{matches} companies matched, so this is not one company."
        elif matches == 0:
            reason = "No company matched."
        else:
            reason = "The company match is below the confidence cutoff."
        return Decision(
            "UNVERIFIABLE",
            "R1",
            reason,
            ids("company.match_count", "company.confidence"),
            True,
            version,
        )

    status = value("company.status")
    news = value("news.event")
    if status == "deleted" or news == "shutdown":
        used = "The company record was retired." if status == "deleted" else "A news story says the company shut down."
        return Decision("DEAD", "R2", used, ids("company.status", "news.event"), True, version)

    acquired = value("company.acquired") is True or value("revenue.acquisition_status") not in (None, "", False)
    if acquired or news == "acquired":
        return Decision(
            "ACQUIRED",
            "R3",
            "The company has been acquired.",
            ids("company.acquired", "revenue.acquisition_status", "news.event"),
            False,
            version,
        )

    left = value("contact.left")
    owner = value("finance_owner.present")
    if left is True:
        if owner is True:
            return Decision(
                "CONTACT_LEFT",
                "R4",
                "The contact on file has left, and someone in finance is still at the company.",
                ids("contact.left", "finance_owner.present"),
                False,
                version,
            )
        return Decision(
            "UNVERIFIABLE",
            "R1",
            "The contact on file has left, and no current finance owner was found.",
            ids("contact.left", "finance_owner.present"),
            True,
            version,
        )

    growth = value("company.growth_6m")
    tremor_p = None if not tremor else tremor.get("p_distress")
    distressed = False
    if tremor_p is not None and float(tremor_p) >= float(policy["distress"]["tremor_threshold"]):
        distressed = True
    elif growth is not None and float(growth) <= float(policy["distress"]["fallback_growth_6m"]):
        distressed = True
    if distressed:
        mrr_dollars = _mrr_cents(customer) / 100
        human = mrr_dollars >= float(policy["needs_human"]["distress_mrr_at_least"])
        return Decision(
            "DISTRESS",
            "R5",
            "The company is shrinking, so a harsher chase waits.",
            ids("company.growth_6m"),
            human,
            version,
        )

    if value("billing_contact.on_file") is False and left is None and owner is True and status == "active":
        return Decision(
            "CARD_ISSUE",
            "R6",
            "There is no billing contact on file, and someone in finance is still at the company.",
            ids("billing_contact.on_file", "finance_owner.present", "company.status"),
            False,
            version,
        )

    if left is False and owner is True and status == "active":
        return Decision(
            "CARD_ISSUE",
            "R6",
            "The contact is still at the company, and nothing else explains the failed payment.",
            ids("contact.left", "finance_owner.present", "company.status"),
            False,
            version,
        )

    return Decision(
        "UNVERIFIABLE",
        "R1",
        "A fact needed to decide is missing, so a person has to look.",
        ids("company.status", "contact.left", "finance_owner.present", "company.growth_6m"),
        True,
        version,
    )


def _mrr_cents(customer) -> int:
    if isinstance(customer, dict):
        return int(customer["mrr_cents"])
    return int(customer.mrr_cents)
