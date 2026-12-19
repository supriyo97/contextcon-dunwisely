"""One path per case type. Rules only. No saved responses required."""

from app.models import load_policy
from app.rules import decide

POLICY = load_policy()


def _customer(mrr_cents: int = 100000) -> dict:
    return {"mrr_cents": mrr_cents}


def _company(matches: int = 1, confidence: float | None = 1.0) -> dict:
    return {"match_count": matches, "confidence": confidence}


def _signals(**fields) -> list[dict]:
    return [{"signal_id": f"S-{name}", "field": name, "value": value} for name, value in fields.items()]


def test_many_matches_are_unverifiable_even_at_full_confidence() -> None:
    decision = decide([], _company(25, 1.0), None, _customer(), POLICY)
    assert decision.case_type == "UNVERIFIABLE"
    assert decision.rule_id == "R1"
    assert decision.needs_human is True
    assert "25 companies matched" in decision.reason


def test_low_confidence_is_unverifiable() -> None:
    decision = decide([], _company(1, 0.5), None, _customer(), POLICY)
    assert decision.rule_id == "R1"


def test_deleted_status_is_dead() -> None:
    decision = decide(_signals(**{"company.status": "deleted"}), _company(), None, _customer(), POLICY)
    assert decision.case_type == "DEAD"
    assert decision.rule_id == "R2"
    assert decision.needs_human is True


def test_shutdown_news_beats_an_acquisition() -> None:
    signals = _signals(**{"company.status": "active", "news.event": "shutdown", "company.acquired": True})
    decision = decide(signals, _company(), None, _customer(), POLICY)
    assert decision.case_type == "DEAD"
    assert decision.rule_id == "R2"


def test_acquisition_does_not_ask_a_person() -> None:
    signals = _signals(**{"company.status": "active", "company.acquired": True, "company.growth_6m": -0.3})
    decision = decide(signals, _company(), None, _customer(200000), POLICY)
    assert decision.case_type == "ACQUIRED"
    assert decision.rule_id == "R3"
    assert decision.needs_human is False


def test_contact_left_beats_distress() -> None:
    signals = _signals(**{
        "company.status": "active",
        "company.acquired": False,
        "company.growth_6m": -0.6,
        "contact.left": True,
        "finance_owner.present": True,
    })
    decision = decide(signals, _company(), None, _customer(80000), POLICY)
    assert decision.case_type == "CONTACT_LEFT"
    assert decision.rule_id == "R4"
    assert decision.needs_human is False


def test_leaver_without_a_finance_owner_is_unverifiable() -> None:
    signals = _signals(**{"company.status": "active", "company.acquired": False, "contact.left": True, "finance_owner.present": False})
    decision = decide(signals, _company(), None, _customer(), POLICY)
    assert decision.case_type == "UNVERIFIABLE"
    assert decision.rule_id == "R1"


def test_large_distress_asks_a_person_and_small_distress_does_not() -> None:
    signals = _signals(**{
        "company.status": "active",
        "company.acquired": False,
        "company.growth_6m": -0.2,
        "contact.left": False,
        "finance_owner.present": True,
    })
    large = decide(signals, _company(), None, _customer(320000), POLICY)
    small = decide(signals, _company(), None, _customer(110000), POLICY)
    assert large.case_type == "DISTRESS" and large.needs_human is True
    assert small.case_type == "DISTRESS" and small.needs_human is False
    assert large.rule_id == "R5"


def test_tremor_can_mark_distress_when_headcount_is_flat() -> None:
    signals = _signals(**{"company.status": "active", "company.acquired": False, "company.growth_6m": -0.02, "contact.left": False})
    decision = decide(signals, _company(), {"p_distress": 0.8}, _customer(110000), POLICY)
    assert decision.case_type == "DISTRESS"


def test_healthy_company_is_a_card_issue() -> None:
    signals = _signals(**{
        "company.status": "active",
        "company.acquired": False,
        "company.growth_6m": -0.03,
        "contact.left": False,
        "finance_owner.present": True,
    })
    decision = decide(signals, _company(), None, _customer(90000), POLICY)
    assert decision.case_type == "CARD_ISSUE"
    assert decision.rule_id == "R6"
    assert decision.needs_human is False


def test_missing_contact_fact_does_not_guess_a_card_issue() -> None:
    signals = _signals(**{"company.status": "active", "company.acquired": False, "company.growth_6m": -0.03, "finance_owner.present": True})
    decision = decide(signals, _company(), None, _customer(), POLICY)
    assert decision.case_type == "UNVERIFIABLE"
