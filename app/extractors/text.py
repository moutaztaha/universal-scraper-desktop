"""Text cleaning, entity unescaping, hash computation, and date parsing."""

from __future__ import annotations

import hashlib
import html
import re
from datetime import datetime
from typing import Optional


def clean_text(text: Optional[str]) -> str:
    """Clean raw scraped text by unescaping HTML entities and normalizing whitespace."""
    if not text:
        return ""
    # Unescape HTML entities
    unescaped = html.unescape(text)
    # Replace non-breaking spaces with standard space
    unescaped = unescaped.replace("\xa0", " ")
    # Collapse multiple whitespaces and trim
    cleaned = re.sub(r"\s+", " ", unescaped).strip()
    return cleaned


def compute_sha256(content: str | bytes) -> str:
    """Compute deterministic SHA-256 hash."""
    if isinstance(content, str):
        content = content.encode("utf-8")
    return hashlib.sha256(content).hexdigest()


def parse_date(date_str: Optional[str]) -> Optional[datetime]:
    """Parse common web/forum date formats into datetime object."""
    if not date_str:
        return None

    cleaned = clean_text(date_str)
    formats = [
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%d",
        "%d-%m-%Y %H:%M",
        "%d.%m.%Y %H:%M",
        "%d-%b-%Y %H:%M",
        "%d-%b-%y %H:%M",
        "%b %d, %Y",
        "%B %d, %Y",
    ]

    for fmt in formats:
        try:
            return datetime.strptime(cleaned, fmt)
        except ValueError:
            continue

    # ISO format fallback
    try:
        return datetime.fromisoformat(cleaned.replace("Z", "+00:00"))
    except Exception:
        pass

    return None
