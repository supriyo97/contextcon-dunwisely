"""Plain names for the steps a case already recorded."""

from __future__ import annotations

LABELS = {
    "ingest": "Opened the case from the failed payment.",
    "identify": "Checked which company this is.",
    "budget:identify": "Stopped before the company check. The case budget was used up.",
    "enrich": "Read the company record: status, headcount, funding, and news.",
    "budget:enrich": "Stopped before the company record. The case budget was used up.",
    "stop:match": "Stopped. More than one company matched, or the match was too weak.",
    "stop:after-enrich": "Stopped after the company record. That was enough to decide.",
    "web": "Read a saved news search for a shutdown.",
    "budget:web": "Skipped the news search. The case budget was used up.",
    "stop:after-news": "Stopped after the news. The company has shut down or been acquired.",
    "stop:no-contact": "Stopped. A fact about the billing contact is missing.",
    "current-finance": "Looked for someone in finance who still works there.",
    "budget:current": "Skipped the finance search. The case budget was used up.",
    "past-finance": "Checked whether the billing contact has left.",
    "budget:past": "Skipped that check. The case budget was used up.",
    "stop:people": "Finished the people check.",
    "forecast": "Did not run a forecast. Shrinkage uses the last six months of headcount.",
    "write:template": "Wrote the email from the case facts.",
    "write:model": "Wrote the email with the model, then checked every claim against a fact.",
    "act:sent": "Sent the email.",
    "act:approval": "A person has to decide before anything else is sent.",
    "act:blocked": "Did not send. The address is not allowed.",
    "wait:reply": "A reply arrived.",
    "wait:approval": "A person answered the hold.",
    "wait:timeout": "Nobody replied in time.",
    "follow_up:redirect": "The reply named someone else, so the note is rewritten for that role.",
    "follow_up:paid": "The reply says the invoice was paid.",
    "follow_up:other": "The reply is neither a payment nor a new recipient.",
    "close:closed": "Closed the case.",
    "close:escalated": "Handed the case to a person. Nothing further was sent.",
}


def stages(trace: list[str] | None, *, status: str, case_type: str = "", decision_label: str = "") -> list[dict]:
    """The ten boxes from the architecture diagram, marked for this case."""
    tokens = list(trace or [])

    def hit(*names: str) -> bool:
        return any(token == name or token.startswith(name) for token in tokens for name in names)

    sent = "act:sent" in tokens
    held = "act:approval" in tokens or "act:blocked" in tokens
    followed = hit("follow_up:")
    closed = hit("close:") or status in {"closed", "escalated"}
    investigate = hit("enrich", "web", "current-finance", "past-finance", "stop:", "budget:")
    boxes = [
        ("1", "Ingest", "Payment failed", "navy", "ingest" in tokens),
        ("2", "Resolve", "Which company", "amber", hit("identify")),
        ("3", "Investigate", "People and news", "amber", investigate),
        ("4", "Forecast", "Skipped", "steel", False),
        ("5", "Decide", decision_label or "Rules", "purple", bool(case_type)),
        ("6", "Write", "Email from the facts", "navy", hit("write:")),
        ("7", "Act", "Sent" if sent else ("Held" if held else "Send or hold"), "red" if held and not sent else "green", sent or held),
        ("8", "Wait", "Reply or approval", "navy", hit("wait:") or status == "waiting" or followed or closed),
        ("9", "Follow up", "Read the reply", "navy", followed),
        ("10", "Close", "Handed over" if status == "escalated" else "Done", "red" if status == "escalated" else "green", closed),
    ]
    if status == "waiting":
        current = 7
    elif status == "needs_human":
        current = 6
    elif status in {"closed", "escalated"}:
        current = -1
    else:
        current = max((index for index, box in enumerate(boxes) if box[4]), default=-1)
    return [
        {
            "num": num,
            "name": name,
            "line": line,
            "tone": tone,
            "on": on,
            "current": index == current,
            "skip": name == "Forecast",
        }
        for index, (num, name, line, tone, on) in enumerate(boxes)
    ]


def outcome(trace: list[str] | None, *, status: str, case_type: str = "") -> str:
    """One sentence a recording can read without opening the email."""
    tokens = list(trace or [])
    sent = "act:sent" in tokens
    followed = any(token.startswith("follow_up:") for token in tokens)
    if status == "waiting" and followed:
        return "The reply named someone else. A new note was sent. Waiting again."
    if status == "waiting" and sent:
        return "Email sent. Waiting for a reply."
    if status == "needs_human" and case_type == "DISTRESS":
        return "Held. The company is shrinking. Approve sends the note. Reject sends nothing."
    if status == "needs_human" and sent:
        return "A reply needs a person. Approving closes the case and sends nothing more."
    if status == "needs_human":
        return "Stopped. A person has to decide. No email is sent."
    if status == "escalated":
        return "Handed to a person. Nothing further is sent."
    if status == "closed":
        return "Closed. Nothing further is sent."
    return "The agent is still working."


def describe(trace: list[str] | None, *, status: str, case_type: str = "") -> list[str]:
    tokens = list(trace or [])
    steps = [LABELS.get(token, token) for token in tokens]
    if status == "waiting" and (not steps or steps[-1] != "Waiting for a reply."):
        steps.append("Waiting for a reply.")
    if status == "needs_human":
        sent = "act:sent" in tokens
        if sent:
            steps.append("A reply needs a person. Approving closes the case and sends nothing more.")
        elif case_type == "DISTRESS":
            steps.append("Still waiting. Approve sends the held note. Reject sends nothing.")
        else:
            steps.append("Still waiting. Approve records the decision. Reject hands it back. No email is sent.")
    return steps
