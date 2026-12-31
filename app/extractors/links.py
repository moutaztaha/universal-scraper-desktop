"""URL normalization, canonicalization, and parameter handling."""

from __future__ import annotations

import re
from urllib.parse import urlparse, urlunparse, urljoin, parse_qsl, urlencode
from typing import Optional

TRACKING_PARAMS = {
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "fbclid",
    "gclid",
    "ref",
    "session",
    "sid",
}


def is_valid_crawl_url(url: Optional[str]) -> bool:
    """Validate that a URL uses http or https scheme and contains a valid network host."""
    if not url or not isinstance(url, str):
        return False
    parsed = urlparse(url.strip())
    if parsed.scheme.lower() not in ("http", "https"):
        return False
    if not parsed.netloc:
        return False
    return True


def normalize_url(url: str, base_url: Optional[str] = None) -> str:
    """Normalize a URL: resolve relative URLs, strip fragments, lowercase scheme/host, restrict to http/https."""
    if not url or not isinstance(url, str):
        return ""
    
    clean_url = url.strip()
    if base_url:
        clean_url = urljoin(base_url, clean_url)

    if not is_valid_crawl_url(clean_url):
        return ""

    parsed = urlparse(clean_url)
    scheme = parsed.scheme.lower()
    netloc = parsed.netloc.lower()
    path = parsed.path or "/"

    # Strip fragments
    fragment = ""

    return urlunparse((scheme, netloc, path, parsed.params, parsed.query, fragment))


def canonicalize_url(url: str, base_url: Optional[str] = None, strip_tracking: bool = True) -> str:
    """Create a canonical version of a URL for deduplication."""
    norm = normalize_url(url, base_url)
    if not norm:
        return ""

    parsed = urlparse(norm)
    query_params = parse_qsl(parsed.query, keep_blank_values=False)

    filtered_params = []
    for k, v in query_params:
        if strip_tracking and k.lower() in TRACKING_PARAMS:
            continue
        filtered_params.append((k, v))

    # Sort query parameters deterministically
    filtered_params.sort(key=lambda x: (x[0], x[1]))
    new_query = urlencode(filtered_params)

    # Normalize trailing slash on path (except root /)
    path = parsed.path
    if path != "/" and path.endswith("/"):
        path = path.rstrip("/")

    return urlunparse((parsed.scheme, parsed.netloc, path, parsed.params, new_query, ""))


def extract_topic_id(url: str) -> Optional[str]:
    """Extract topic ID from query parameters or path structure.
    
    Common patterns:
    - viewtopic.php?t=12345
    - topic/12345
    - t=12345
    """
    if not url:
        return None
    
    # 1. Check query parameter t= or id=
    parsed = urlparse(url)
    params = dict(parse_qsl(parsed.query))
    if "t" in params and params["t"].isdigit():
        return params["t"]
    if "topic_id" in params and params["topic_id"].isdigit():
        return params["topic_id"]
    if "id" in params and params["id"].isdigit():
        return params["id"]

    # 2. Regex fallback for path patterns (e.g., /threads/slug-1234/, /topic/1234, viewtopic.php?t=1234)
    match = re.search(r"(?:viewtopic\.php\?t=|/topics?/|/threads?/|/t/|thread-)(?:.*?[_-])?(\d+)(?:/|\.html)?$", url, re.IGNORECASE)
    if match:
        return match.group(1)

    # General trailing ID fallback: /...-1234/ or /...-1234
    trailing_match = re.search(r"[-_/](\d+)/?$", url)
    if trailing_match:
        return trailing_match.group(1)

    return None


def build_page_offset_url(base_url: str, page_number: int, items_per_page: int = 50) -> str:
    """Build a listing URL for a specific 1-indexed page number.
    
    Handles standard phpBB forum offset parameter (&start=N) where page 1 has no start,
    page 2 has start=50, page 3 has start=100, etc. Also handles query parameters like ?page=N.
    """
    if not base_url or not isinstance(base_url, str):
        return base_url or ""
    
    parsed = urlparse(base_url.strip())
    params_list = parse_qsl(parsed.query, keep_blank_values=True)
    params_dict = dict(params_list)

    if page_number <= 1:
        # Page 1: strip start / page / p parameter
        filtered_params = [(k, v) for k, v in params_list if k not in ("start", "page", "p")]
        new_q = urlencode(filtered_params)
        return urlunparse((parsed.scheme, parsed.netloc, parsed.path, parsed.params, new_q, ""))

    if "page" in params_dict:
        params_dict["page"] = str(page_number)
    elif "p" in params_dict and not ("f" in params_dict or "t" in params_dict):
        params_dict["p"] = str(page_number)
    else:
        # Standard forum offset parameter (start = (page - 1) * items_per_page)
        offset = (page_number - 1) * items_per_page
        params_dict["start"] = str(offset)

    new_q = urlencode(list(params_dict.items()))
    return urlunparse((parsed.scheme, parsed.netloc, parsed.path, parsed.params, new_q, ""))

