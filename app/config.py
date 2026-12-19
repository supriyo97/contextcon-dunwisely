"""Load settings from .env. Fails with the name of anything missing."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]

REQUIRED = (
    "CRUSTDATA_API_KEY",
    "LLM_PRIMARY_KEY",
    "LLM_PRIMARY_MODEL",
    "LLM_BACKUP_MODEL",
)


def load_config(env_file: Path | None = None) -> dict:
    path = ROOT / ".env" if env_file is None else env_file
    if path.is_file():
        load_dotenv(path, override=False)
    missing = [key for key in REQUIRED if not os.environ.get(key)]
    if missing:
        names = ", ".join(missing)
        raise SystemExit(f"Missing {names}. Add them to .env and run again.")
    return {
        "crustdata_key": os.environ["CRUSTDATA_API_KEY"],
        "crustdata_version": os.environ.get("CRUSTDATA_API_VERSION", "2025-11-01"),
        "llm_base": os.environ.get(
            "LLM_PRIMARY_BASE_URL",
            "https://generativelanguage.googleapis.com/v1beta/openai/",
        ),
        "llm_key": os.environ["LLM_PRIMARY_KEY"],
        "llm_model": os.environ["LLM_PRIMARY_MODEL"],
        "llm_backup_base": os.environ.get(
            "LLM_BACKUP_BASE_URL",
            "https://generativelanguage.googleapis.com/v1beta/openai/",
        ),
        "llm_backup_key": os.environ.get("LLM_BACKUP_KEY") or os.environ["LLM_PRIMARY_KEY"],
        "llm_backup_model": os.environ["LLM_BACKUP_MODEL"],
        "credit_cap": float(os.environ.get("P0_CREDIT_CAP", "50")),
        "data_mode": os.environ.get("DATA_MODE", "saved"),
        "hard_cap": float(os.environ.get("CREDIT_HARD_CAP", "3000")),
        "tremor_cap": float(os.environ.get("TREMOR_CREDIT_CAP", "7000")),
        "bucket": os.environ.get("CREDIT_BUCKET", "dev"),
        "tremor_enabled": os.environ.get("TREMOR_ENABLED", "0") == "1",
        "db_path": os.environ.get("DB_PATH", "dunwisely.db"),
    }
