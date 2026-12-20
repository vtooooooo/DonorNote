"""Remove personal identifiers before text leaves the machine or is stored in logs."""
from __future__ import annotations

import re

EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE = re.compile(r"(?:\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}")
STREET = re.compile(r"\b\d{1,5}\s+(?:[A-Z][a-z]+\s){1,3}(?:Street|St|Avenue|Ave|Road|Rd|Lane|Ln|Drive|Dr|Boulevard|Blvd)\b\.?")


def redact(text: str, names: list[str] | None = None) -> str:
    """Replace emails, phone numbers, street addresses and known names with placeholders.

    `names` should hold the constituent's (and any known family members') names from the
    CRM record. Each full name and each name part of 3+ letters is replaced.
    """
    out = EMAIL.sub("[EMAIL]", text)
    out = PHONE.sub("[PHONE]", out)
    out = STREET.sub("[ADDRESS]", out)
    for name in names or []:
        parts = [name] + [p for p in name.split() if len(p) >= 3]
        for part in sorted(set(parts), key=len, reverse=True):
            out = re.sub(rf"\b{re.escape(part)}\b(?:'s)?", lambda m: "[NAME]'s" if m.group(0).endswith("'s") else "[NAME]", out)
    return out
