"""The only module that sends or reads email."""

from __future__ import annotations

import os
import smtplib
import uuid
from email.message import EmailMessage
from urllib.parse import quote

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

    def check(self, to_email: str, extra: list[str] | None = None) -> None:
        case_list = extra or []
        allowed = to_email in self.allowlist or (self.mode in {"fake", "mailpit"} and to_email in case_list)
        local_sink = self.mode in {"fake", "mailpit"} and not self.allowlist and not case_list and to_email == SINK
        if not allowed and not local_sink:
            raise NotAllowlisted(f"{to_email} is not on the allowlist.")
        if len(self.sent) >= self.cap:
            raise DailyCapReached(f"The daily send cap is {self.cap}.")


class FakeMailer(_Gate):
    def __init__(self, allowlist: list[str] | None = None, cap: int = 50) -> None:
        super().__init__("fake", allowlist or [], cap)

    def send(self, case_id: str, to_email: str, subject: str, body: str, extra: list[str] | None = None) -> dict:
        self.check(to_email, extra)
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

    def send(self, case_id: str, to_email: str, subject: str, body: str, extra: list[str] | None = None) -> dict:
        self.check(to_email, extra)
        message = EmailMessage()
        message["From"] = "Ledgerline <ledgerline@localhost>"
        message["To"] = to_email
        message["Subject"] = subject
        thread_id = f"<{case_id}@ledgerline.test>"
        message_id = f"<{case_id}-{uuid.uuid4().hex[:8]}@ledgerline.test>"
        message["Message-ID"] = message_id
        message.set_content(body)
        with smtplib.SMTP(self.host, self.port, timeout=10) as smtp:
            smtp.send_message(message)
        self.sent.append({"to": to_email, "subject": subject})
        return {"message_id": message_id, "thread_id": thread_id}

    def poll(self) -> list[dict]:
        # Confirmed from this Mailpit's OpenAPI: GET /api/v1/messages, field "messages".
        response = httpx.get(f"{self.api}/api/v1/messages", timeout=10.0)
        if response.status_code != 200:
            raise MailError(f"Mailpit returned {response.status_code}.")
        body = response.json()
        found = []
        for item in body.get("messages") or []:
            message_id = item.get("ID")
            detail = httpx.get(f"{self.api}/api/v1/message/{message_id}", timeout=10.0)
            payload = detail.json() if detail.status_code == 200 else {}
            sender = payload.get("From") or {}
            found.append({
                "message_id": message_id,
                "subject": item.get("Subject"),
                "to": item.get("To"),
                "text": payload.get("Text") or "",
                "from": sender.get("Address") if isinstance(sender, dict) else "",
            })
        return found


class AgentMailMailer(_Gate):
    """POST /v0/inboxes/{inbox_id}/messages/send. Confirmed from the AgentMail send docs on 19 Dec."""

    def __init__(
        self,
        allowlist: list[str] | None = None,
        cap: int = 50,
        api_key: str = "",
        inbox_id: str = "",
        post=None,
    ) -> None:
        super().__init__("agentmail", allowlist or [], cap)
        self.api_key = api_key
        self.inbox_id = inbox_id
        self._post = post or _agentmail_post

    def send(self, case_id: str, to_email: str, subject: str, body: str, extra: list[str] | None = None) -> dict:
        del case_id, extra
        self.check(to_email)
        if not self.api_key or not self.inbox_id:
            raise MailError("AgentMail is missing a key or an inbox.")
        inbox = quote(self.inbox_id, safe="")
        url = f"https://api.agentmail.to/v0/inboxes/{inbox}/messages/send"
        response = self._post(
            url,
            {
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            {"to": to_email, "subject": subject, "text": body},
        )
        if response.status_code != 200:
            raise MailError(f"AgentMail returned {response.status_code}.")
        data = response.json()
        message_id = data.get("message_id")
        thread_id = data.get("thread_id")
        if not message_id or not thread_id:
            raise MailError("AgentMail accepted the send but did not return a message id.")
        self.sent.append({"to": to_email, "subject": subject})
        return {"message_id": message_id, "thread_id": thread_id}

    def poll(self) -> list[dict]:
        if not self.api_key or not self.inbox_id:
            return []
        inbox = quote(self.inbox_id, safe="")
        response = httpx.get(
            f"https://api.agentmail.to/v0/inboxes/{inbox}/messages",
            headers={"Authorization": f"Bearer {self.api_key}"},
            params={"limit": 10},
            timeout=30.0,
        )
        if response.status_code != 200:
            raise MailError(f"AgentMail list returned {response.status_code}.")
        found = []
        for item in response.json().get("messages") or []:
            found.append({
                "message_id": item.get("message_id"),
                "subject": item.get("subject"),
                "labels": item.get("labels") or [],
                "from": item.get("from") or "",
                "text": item.get("text") or item.get("preview") or "",
            })
        return found


def _agentmail_post(url: str, headers: dict, payload: dict):
    return httpx.post(url, headers=headers, json=payload, timeout=30.0)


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
        return AgentMailMailer(
            allowlist,
            cap,
            api_key=os.environ.get("AGENTMAIL_API_KEY", ""),
            inbox_id=os.environ.get("AGENTMAIL_INBOX_ID", ""),
        )
    return FakeMailer(allowlist, cap)
