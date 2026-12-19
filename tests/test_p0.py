from pathlib import Path

import pytest

from app.config import load_config
from app.p0_probe import would_exceed


def test_missing_env_names_the_keys(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for key in (
        "CRUSTDATA_API_KEY",
        "LLM_PRIMARY_KEY",
        "LLM_PRIMARY_MODEL",
        "LLM_BACKUP_MODEL",
    ):
        monkeypatch.delenv(key, raising=False)
    with pytest.raises(SystemExit) as raised:
        load_config(tmp_path / "missing.env")
    message = str(raised.value)
    assert "CRUSTDATA_API_KEY" in message
    assert "LLM_PRIMARY_MODEL" in message


def test_credit_cap_stops_before_the_call() -> None:
    assert would_exceed(40, 15, 50) is True
    assert would_exceed(40, 10, 50) is False


def test_saved_private_is_ignored() -> None:
    text = Path(__file__).resolve().parents[1].joinpath(".gitignore").read_text()
    assert "saved/private/" in text
    assert ".env" in text
    assert ".venv/" in text
