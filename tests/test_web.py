"""The console lists companies and does not print a contact's name."""

import json

from fastapi.testclient import TestClient

from app.config import ROOT
from app.web import app


def test_cases_page_lists_retool_and_hides_contact_names() -> None:
    client = TestClient(app)
    response = client.get("/")
    assert response.status_code == 200
    assert "Retool" in response.text
    assert "Fail payment" in response.text
    path = ROOT / "saved" / "private" / "customers.json"
    if path.is_file():
        for row in json.loads(path.read_text()):
            name = row.get("contact_name") or ""
            assert not name or name not in response.text


def test_case_detail_and_the_other_screens_open() -> None:
    client = TestClient(app)
    detail = client.get("/cases/C01")
    assert detail.status_code == 200
    assert "Contact left" in detail.text
    assert "What did they reply?" in detail.text
    held = client.get("/cases/C06")
    assert "Approve" in held.text
    assert "Reject" in held.text
    assert "moved on" in detail.text
    assert client.get("/inbox").status_code == 200
    assert client.get("/ledger").status_code == 200
    credits = client.get("/credits")
    assert credits.status_code == 200
    assert "35.73" in credits.text or "seed" in credits.text
