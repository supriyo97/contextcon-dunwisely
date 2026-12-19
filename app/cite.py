"""A sentence that states a fact must point at a signal. The sent email hides the markers."""

from __future__ import annotations

import re

_CITE = re.compile(r"\[(S[A-Za-z0-9_-]+)\]")
_SPLIT = re.compile(r"(?<=[.!?])\s+")


def sentences(text: str) -> list[str]:
    return [part.strip() for part in _SPLIT.split(text.strip()) if part.strip()]


def check_citations(body: str, known_ids: set[str], company: str) -> list[str]:
    """Return one error per sentence that cites an unknown signal or states a claim without one."""
    errors = []
    for sentence in sentences(body):
        cites = _CITE.findall(sentence)
        unknown = [cite for cite in cites if cite not in known_ids]
        if unknown:
            errors.append(f"Unknown citation {unknown[0]}.")
        names_company = bool(company) and company.lower() in sentence.lower()
        has_number = bool(re.search(r"\d", sentence))
        if (names_company or has_number) and not cites:
            errors.append("A sentence that names the company or a number has no citation.")
    return errors


def strip_citations(body: str) -> str:
    return re.sub(r"\s*\[S[A-Za-z0-9_-]+\]", "", body).strip()
