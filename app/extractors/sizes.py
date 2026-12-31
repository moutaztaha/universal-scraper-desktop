"""Torrent size parsing and byte normalization with multi-language and formatting support."""

from __future__ import annotations

import re
from typing import Optional, Tuple

# Multipliers in bytes (binary 1024-based standards typically used in torrents)
UNIT_MULTIPLIERS = {
    "b": 1,
    "byte": 1,
    "bytes": 1,
    "байт": 1,
    "kb": 1024,
    "kib": 1024,
    "кб": 1024,
    "кб.": 1024,
    "k": 1024,
    "mb": 1024**2,
    "mib": 1024**2,
    "мб": 1024**2,
    "мб.": 1024**2,
    "m": 1024**2,
    "gb": 1024**3,
    "gib": 1024**3,
    "гб": 1024**3,
    "гб.": 1024**3,
    "g": 1024**3,
    "tb": 1024**4,
    "tib": 1024**4,
    "тб": 1024**4,
    "тб.": 1024**4,
    "t": 1024**4,
    "pb": 1024**5,
    "pib": 1024**5,
    "пб": 1024**5,
}

# Regex to find number and unit
# Supports numbers with comma or dot decimals, spaces or non-breaking spaces (\xa0),
# and units in English or Cyrillic.
SIZE_PATTERN = re.compile(
    r"""
    (?P<number>\d+(?:[\.,]\d+)?)      # Numeric value e.g. 1.2 or 7,82 or 500
    (?:\s|\u00a0)*                    # Optional regular or non-breaking spaces
    (?P<unit>[a-zA-Zа-яА-ЯёЁ\.]+)      # Unit e.g. GB, ГБ, MB, KB, TB
    """,
    re.VERBOSE | re.IGNORECASE,
)


def parse_torrent_size(raw_text: Optional[str]) -> Tuple[Optional[str], Optional[int]]:
    """Parse a raw string containing a file/torrent size.
    
    Returns:
        (normalized_display_text, bytes_integer)
        e.g. ("7.82 GB", 8396654714)
    """
    if not raw_text or not isinstance(raw_text, str):
        return None, None

    # Replace non-breaking spaces and clean
    cleaned = raw_text.replace("\xa0", " ").strip()
    
    # Try regex match
    match = SIZE_PATTERN.search(cleaned)
    if not match:
        return None, None

    number_str = match.group("number").replace(",", ".")
    unit_str = match.group("unit").strip().lower()

    try:
        val = float(number_str)
    except ValueError:
        return None, None

    # Check unit
    multiplier = UNIT_MULTIPLIERS.get(unit_str)
    if multiplier is None:
        # Check if unit ends with dot or 's'
        stripped_unit = unit_str.rstrip("s.")
        multiplier = UNIT_MULTIPLIERS.get(stripped_unit)

    if multiplier is None:
        return None, None

    size_bytes = int(val * multiplier)

    # Format consistent display string e.g. "7.82 GB"
    if multiplier >= 1024**4:
        display_unit = "TB"
        display_val = f"{val:g}"
    elif multiplier >= 1024**3:
        display_unit = "GB"
        display_val = f"{val:g}"
    elif multiplier >= 1024**2:
        display_unit = "MB"
        display_val = f"{val:g}"
    elif multiplier >= 1024:
        display_unit = "KB"
        display_val = f"{val:g}"
    else:
        display_unit = "B"
        display_val = f"{val:g}"

    display_text = f"{display_val} {display_unit}"
    return display_text, size_bytes


def format_bytes(size_bytes: Optional[int]) -> str:
    """Format an integer byte count into a readable string."""
    if size_bytes is None or size_bytes < 0:
        return "Unknown"
    
    for unit in ["B", "KB", "MB", "GB", "TB", "PB"]:
        if size_bytes < 1024.0:
            return f"{size_bytes:.2f} {unit}"
        size_bytes /= 1024.0
    return f"{size_bytes:.2f} PB"
