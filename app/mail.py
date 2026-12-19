"""The only module that sends or reads email."""

from __future__ import annotations

import os
import smtplib
from email.message import EmailMessage

import httpx

from app.config import load_config

# Local sink. Mailpit keeps it on this machine. It is not a person.
SINK = "inbox@ledgerline.test"


class NotAllowlisted(Exception):
    pass


class DailyCapReached(Exception):
    pass


class MailError(Exception):
    pass


def allowlist_from_env() -> list[str]:
    load_config()
    raw = os.environ.get("MAIL_ALLOWLIST", "")
    return [item.strip() for item in raw.split(",") if item.strip()]


class _Gate:
    def __init__(self, mode: str, allowlist: list[str], cap: int) -> None:
        self.mode = mode
        self.allowlist = allowlist
        self.cap = cap
        self.sent: list[dict] = []

    def recipient(self) -> str:
        if self.allowlist:
            return self.allowlist[0]
        return SINK

    def check(self, to_email: str) -> None:
        allowed = to_email in self.allowlist
        local_sink = self.mode in {"fake", "mailpit"} and not self.allowlist and to_email == SINK
        if not allowed and not local_sink:
            raise NotAllowlisted(f"{to_email} is not on the allowlist.")
        if len(self.sent) >= self.cap:
            raise DailyCapReached(f"The daily send cap is {self.cap}.")


class FakeMailer(_Gate):
    def __init__(self, allowlist: list[str] | None = None, cap: int = 50) -> None:
        super().__init__("fake", allowlist or [], cap)

    def send(self, case_id: str, to_email: str, subject: str, body: str) -> dict:
        self.check(to_email)
        message = {
            "message_id": f"{case_id}-{len(self.sent) + 1}",
            "thread_id": f"{case_id}@ledgerline.test",
            "case_id": case_id,
            "to": to_email,
            "subject": subject,
            "body": body,
        }
        self.sent.append(message)
        return {"message_id": message["message_id"], "thread_id": message["thread_id"]}

    def poll(self) -> list[dict]:
        return list(self.sent)


class MailpitMailer(_Gate):
    def __init__(self, smtp: str, api: str, allowlist: list[str] | None = None, cap: int = 50) -> None:
        super().__init__("mailpit", allowlist or [], cap)
        host, _, port = smtp.partition(":")
        self.host = host or "localhost"
        self.port = int(port or "1025")
        self.api = api.rstrip("/")

    def send(self, case_id: str, to_email: str, subject: str, body: str) -> dict:
        self.check(to_email)
        message = EmailMessage()
        message["From"] = "Ledgerline <ledgerline@localhost>"
        message["To"] = to_email
        message["Subject"] = subject
        message_id = f"<{case_id}@ledgerline.test>"
        message["Message-ID"] = message_id
        message.set_content(body)
        with smtplib.SMTP(self.host, self.port, timeout=10) as smtp:
            smtp.send_message(message)
        self.sent.append({"to": to_email, "subject": subject})
        return {"message_id": message_id, "thread_id": message_id}

    def poll(self) -> list[dict]:
        # Confirmed from this Mailpit's OpenAPI: GET /api/v1/messages, field "messages".
        response = httpx.get(f"{self.api}/api/v1/messages", timeout=10.0)
        if response.status_code != 200:
            raise MailError(f"Mailpit returned {response.status_code}.")
        body = response.json()
        found = []
        for item in body.get("messages") or []:
            found.append({
                "message_id": item.get("ID"),
                "subject": item.get("Subject"),
                "to": item.get("To"),
            })
        return found


class AgentMailMailer(_Gate):
    """Sends stay off until an address is allowlisted. Listing already returned 200."""

    def __init__(self, allowlist: list[str] | None = None, cap: int = 50) -> None:
        super().__init__("agentmail", allowlist or [], cap)

    def send(self, case_id: str, to_email: str, subject: str, body: str) -> dict:
        del case_id, subject, body
        self.check(to_email)
        raise MailError("AgentMail send is not turned on. The allowlist was empty when this was built, and a real send waits for that address.")

    def poll(self) -> list[dict]:
        return []


def open_mailer(cfg: dict | None = None):
    del cfg
    load_config()
    mode = os.environ.get("MAIL_MODE", "fake")
    allowlist = allowlist_from_env()
    cap = int(os.environ.get("MAIL_DAILY_SEND_CAP", "50"))
    if mode == "mailpit":
        return MailpitMailer(
            os.environ.get("MAILPIT_SMTP", "localhost:1025"),
            os.environ.get("MAILPIT_API", "http://localhost:8025"),
            allowlist,
            cap,
        )
    if mode == "agentmail":
        return AgentMailMailer(allowlist, cap)
    return FakeMailer(allowlist, cap)
