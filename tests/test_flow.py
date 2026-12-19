"""The case page names each step the agent took."""

from app.flow import describe


def test_a_sent_case_ends_waiting_for_a_reply() -> None:
    steps = describe(
        ["ingest", "identify", "enrich", "current-finance", "past-finance", "forecast", "write:template", "act:sent"],
        status="waiting",
    )
    assert steps[0] == "Opened the case from the failed payment."
    assert "Checked whether the billing contact has left." in steps
    assert steps[-1] == "Waiting for a reply."


def test_a_held_distress_case_says_approve_sends_the_note() -> None:
    steps = describe(
        ["identify", "enrich", "forecast", "act:approval"],
        status="needs_human",
        case_type="DISTRESS",
    )
    assert "Approve sends the held note" in steps[-1]


def test_a_held_shutdown_does_not_promise_an_email() -> None:
    steps = describe(["identify", "web", "act:approval"], status="needs_human", case_type="DEAD")
    assert "No email is sent" in steps[-1]
    assert "sends the held note" not in steps[-1]


def test_a_second_send_still_ends_waiting_for_a_reply() -> None:
    steps = describe(
        ["act:sent", "wait:reply", "follow_up:redirect", "write:template", "act:sent"],
        status="waiting",
    )
    assert steps[-1] == "Waiting for a reply."


def test_the_architecture_board_marks_the_steps_this_case_reached() -> None:
    from app.flow import stages

    board = stages(
        ["ingest", "identify", "enrich", "forecast", "write:template", "act:sent"],
        status="waiting",
        case_type="CONTACT_LEFT",
        decision_label="Contact left",
    )
    assert [box["name"] for box in board] == [
        "Ingest", "Resolve", "Investigate", "Forecast", "Decide", "Write", "Act", "Wait", "Follow up", "Close",
    ]
    assert board[1]["tone"] == "amber" and board[1]["on"] is True
    assert board[4]["line"] == "Contact left"
    assert board[6]["line"] == "Sent" and board[6]["tone"] == "green"
    assert board[7]["current"] is True
    assert board[9]["on"] is False
    again = stages(
        ["ingest", "identify", "write:template", "act:sent", "wait:reply", "follow_up:redirect", "write:template", "act:sent"],
        status="waiting",
        case_type="CONTACT_LEFT",
        decision_label="Contact left",
    )
    assert again[7]["current"] is True
    assert again[8]["on"] is True


def test_the_outcome_is_one_sentence_a_recording_can_read() -> None:
    from app.flow import outcome

    assert outcome(["act:sent"], status="waiting") == "Email sent. Waiting for a reply."
    assert "Approve sends the note" in outcome(["act:approval"], status="needs_human", case_type="DISTRESS")
    assert outcome(["act:approval"], status="needs_human", case_type="DEAD").startswith("Stopped.")


def test_an_unknown_step_is_shown_rather_than_dropped() -> None:
    assert describe(["made-up"], status="closed") == ["made-up"]
