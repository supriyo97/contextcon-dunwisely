"""Append-only case history. Update and delete are refused by the database."""

from __future__ import annotations

import sqlite3

from app.db import append_ledger
from app.models import LedgerEntry


def append(conn: sqlite3.Connection, entry: LedgerEntry) -> None:
    append_ledger(conn, entry)
