"""Filesystem safety utilities and path sanitization for Windows."""

from __future__ import annotations

import re
from pathlib import Path

# Characters not allowed in Windows filenames: \ / : * ? " < > |
INVALID_CHARS = re.compile(r'[\\/:*?"<>|\x00-\x1f]')


def sanitize_filename(name: str, max_length: int = 150) -> str:
    """Sanitize a string for use as a file or folder name in Windows."""
    if not name:
        return "unnamed"
    # Replace invalid chars with underscore
    sanitized = INVALID_CHARS.sub("_", name)
    # Remove leading/trailing dots and spaces
    sanitized = sanitized.strip(". ")
    if not sanitized:
        sanitized = "unnamed"
    return sanitized[:max_length]


def ensure_directory(path: Path) -> Path:
    """Ensure directory exists and return it."""
    path.mkdir(parents=True, exist_ok=True)
    return path
