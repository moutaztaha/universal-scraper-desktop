"""Video resolution parsing, dimension normalization, and tier classification."""

from __future__ import annotations

import re
from typing import Optional, Tuple

# Dimensions: e.g. 1920x1080, 1280 x 720, 720*480, 720×576
DIM_PATTERN = re.compile(
    r"\b(?P<w>\d{3,4})\s*(?:[xX*×]|\s+by\s+)\s*(?P<h>\d{3,4})\b"
)

# Pixel wording: e.g. "640 pixels, 480 pixels" or "640 px x 480 px"
PIXELS_PATTERN = re.compile(
    r"\b(?P<w>\d{3,4})\s*(?:pixels|px)?\s*[,xX*×]\s*(?P<h>\d{3,4})\s*(?:pixels|px)\b",
    re.IGNORECASE,
)

# Height shorthand: e.g. 2160p, 1080p, 720p, 576p, 480p, 360p, 240p, 1080i
P_PATTERN = re.compile(
    r"\b(?P<h>2160|1080|720|576|540|480|360|240)\s*(?:p|i)\b",
    re.IGNORECASE,
)

# Named standards
K4_PATTERN = re.compile(r"\b(?:4k|2160p|uhd|ultra[\s\-_]*hd)\b", re.IGNORECASE)
FHD_PATTERN = re.compile(r"\b(?:fhd|full[\s\-_]*hd|1080p)\b", re.IGNORECASE)
HD_PATTERN = re.compile(r"\b(?:hd\s*720p?|720p)\b", re.IGNORECASE)


def parse_resolution(*text_sources: Optional[str]) -> Tuple[Optional[str], Optional[int], Optional[int]]:
    """Extract width and height from one or more text sources.
    
    Checks sources in order (e.g. video_specs, video_quality, title).
    Returns (normalized_label, width, height).
    Examples:
        ("1080p", 1920, 1080)
        ("720x480", 720, 480)
        (None, None, None)
    """
    for text in text_sources:
        if not text or not isinstance(text, str):
            continue

        # 1. Look for explicit dimensions (e.g. 1920x1080)
        m = DIM_PATTERN.search(text)
        if m:
            w, h = int(m.group("w")), int(m.group("h"))
            # Ensure w >= h (landscape assumption for video resolution)
            if w < h:
                w, h = h, w
            # Sanity checks for video dimensions (between 160 and 8192)
            if 160 <= w <= 8192 and 120 <= h <= 4320:
                label = f"{h}p" if h in (2160, 1080, 720, 576, 480, 360) else f"{w}x{h}"
                return label, w, h

        # 2. Look for pixel wording e.g. "640 pixels, 480 pixels"
        m_pix = PIXELS_PATTERN.search(text)
        if m_pix:
            w, h = int(m_pix.group("w")), int(m_pix.group("h"))
            if w < h:
                w, h = h, w
            if 160 <= w <= 8192 and 120 <= h <= 4320:
                label = f"{h}p" if h in (2160, 1080, 720, 576, 480, 360) else f"{w}x{h}"
                return label, w, h

        # 3. Look for 4K / UHD
        if K4_PATTERN.search(text):
            return "4K (2160p)", 3840, 2160

        # 4. Look for standard p/i tags
        m_p = P_PATTERN.search(text)
        if m_p:
            h = int(m_p.group("h"))
            # Approximate width based on 16:9 ratio
            w = int(h * 16 / 9)
            return f"{h}p", w, h

    return None, None, None


def get_resolution_tier(height: Optional[int]) -> str:
    """Classify video vertical resolution into human-readable filter tiers."""
    if not height or height <= 0:
        return "Unknown"
    if height >= 720:
        return "HD+ (720p+)"
    if 500 <= height < 720:
        return "576p - 540p"
    if 400 <= height < 500:
        return "480p"
    return "Low (<400p)"
