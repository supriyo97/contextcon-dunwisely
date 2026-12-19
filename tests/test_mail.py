"""Citation check, allowlist, daily cap, model failover, and the template fallback."""

from app.cite import check_citations, strip_citations
from app.llm import EmailDraft, LLM, LLMUnavailable
from app.mail import AgentMailMailer, DailyCapReached, FakeMailer, MailpitMailer, NotAllowlisted, SINK
from app.nodes.write import template_email, write


def _state() -> dict:
    return {
        "case_id": "case-C01",
        "company_name": "Retool",
        "decision": {"case_type": "CONTACT_LEFT"},
        "signals": [
            {"signal_id": "S-company", "field": "company.name", "value": "Retool"},
            {"signal_id": "S-left", "field": "contact.left", "value": True},
            {"signal_id": "S-owner", "field": "finance_owner.present", "value": True},
            {"signal_id": "S-role", "field": "finance_owner.title", "value": "Chief Financial Officer"},
        ],
        "trace": [],
    }


def test_a_company_claim_without_a_citation_fails() -> None:
    errors = check_citations("Retool is still open.", {"S-company"}, "Retool")
    assert errors
    ok = check_citations("Retool is still open [S-company].", {"S-company"}, "Retool")
    assert ok == []


def test_unknown_citation_fails_and_markers_are_removed_for_sending() -> None:
    errors = check_citations("Retool is still open [S-missing].", {"S-company"}, "Retool")
    assert errors
    assert strip_citations("Retool is still open [S-company].") == "Retool is still open."


def test_template_passes_the_citation_check_and_hides_where_anyone_went() -> None:
    subject, body = template_email(_state(), "Ledgerline (demo vendor)")
    assert subject.startswith("[DW-case-C01]")
    assert check_citations(body, {"S-company", "S-left", "S-owner", "S-role"}, "Retool") == []
    assert "moved on" in body
    assert "now at" not in body.lower()


def test_a_second_note_for_the_same_case_gets_its_own_id(monkeypatch) -> None:
    class Dummy:
        def __init__(self, *args, **kwargs):
            del args, kwargs

        def __enter__(self):
            return self

        def __exit__(self, *args):
            del args
            return False

        def send_message(self, message):
            del message

    monkeypatch.setattr("app.mail.smtplib.SMTP", Dummy)
    mailer = MailpitMailer("localhost:1025", "http://localhost:8025", allowlist=["inbox@ledgerline.test"])
    first = mailer.send("case-C01", "inbox@ledgerline.test", "Hi", "Body")
    second = mailer.send("case-C01", "inbox@ledgerline.test", "Hi again", "Body")
    assert first["message_id"] != second["message_id"]
    assert first["thread_id"] == second["thread_id"] == "<case-C01@ledgerline.test>"


def test_allowlist_blocks_a_stranger_and_the_cap_blocks_the_second_send() -> None:
    mailer = FakeMailer(allowlist=["inbox@ledgerline.test"], cap=1)
    mailer.send("case-1", "inbox@ledgerline.test", "hi", "body")
    try:
        mailer.send("case-2", "person@customer.com", "hi", "body")
        raise AssertionError("stranger was accepted")
    except NotAllowlisted:
        pass
    try:
        mailer.send("case-3", "inbox@ledgerline.test", "hi", "body")
        raise AssertionError("cap was ignored")
    except DailyCapReached:
        pass


def test_agentmail_does_not_send_when_the_allowlist_is_empty() -> None:
    def post(url, headers, payload):
        del url, headers, payload
        raise AssertionError("agentmail was called")

    mailer = AgentMailMailer(allowlist=[], api_key="am_test", inbox_id="inbox@agentmail.to", post=post)
    try:
        mailer.send("case-1", SINK, "hi", "body")
        raise AssertionError("agentmail sent")
    except NotAllowlisted:
        pass


def test_agentmail_posts_the_documented_send_body() -> None:
    class Response:
        status_code = 200

        def json(self):
            return {"message_id": "m1", "thread_id": "t1"}

    seen = {}

    def post(url, headers, payload):
        seen["url"] = url
        seen["auth"] = headers["Authorization"]
        seen["payload"] = payload
        return Response()

    mailer = AgentMailMailer(
        allowlist=["judge@ledgerline.test"],
        api_key="am_test",
        inbox_id="inbox@agentmail.to",
        post=post,
    )
    result = mailer.send("case-C01", "judge@ledgerline.test", "Hi", "Body")
    assert result == {"message_id": "m1", "thread_id": "t1"}
    assert seen["url"] == "https://api.agentmail.to/v0/inboxes/inbox%40agentmail.to/messages/send"
    assert seen["auth"] == "Bearer am_test"
    assert seen["payload"] == {"to": "judge@ledgerline.test", "subject": "Hi", "text": "Body"}


def test_a_bad_model_draft_falls_back_to_the_template() -> None:
    def complete(task, variables):
        del task, variables
        return EmailDraft(subject="[DW-case-C01] Retool", body="Retool doubled its team.")

    result = write(_state(), "Ledgerline (demo vendor)", complete)
    assert result["draft"]["source"] == "template"
    assert "moved on" in result["draft"]["rendered"]
    assert "Intended for: Chief Financial Officer at Retool" in result["draft"]["rendered"]
    assert "[S-" not in result["draft"]["rendered"]


def test_primary_failure_uses_the_backup(tmp_path) -> None:
    calls = []

    def post(base, key, body):
        del key
        calls.append(base)
        if base == "primary":
            raise LLMUnavailable("primary down")
        return {"choices": [{"message": {"content": '{"subject": "Hello", "body": "There"}'}}]}

    llm = LLM(
        {"base": "primary", "key": "k", "model": "m"},
        {"base": "backup", "key": "k", "model": "m"},
        cache_dir=tmp_path,
        post=post,
    )
    draft = llm.complete_json("write_email", {
        "token": "DW-case",
        "vendor": "Ledgerline",
        "case_type": "CARD_ISSUE",
        "company": "Retool",
        "signals": "S-company company.name=Retool",
    }, EmailDraft)
    assert draft.subject == "Hello"
    assert calls == ["primary", "backup"]
