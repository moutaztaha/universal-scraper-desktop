"""Unit tests for URL canonicalization, ID extraction, and text normalization."""

from app.extractors.links import normalize_url, canonicalize_url, extract_topic_id
from app.extractors.text import clean_text, compute_sha256, parse_date


def test_url_normalization_and_relative_resolution():
    base = "https://example-forum.org/forum/viewforum.php?f=508"
    rel = "viewtopic.php?t=1001#comments"
    norm = normalize_url(rel, base_url=base)
    assert norm == "https://example-forum.org/forum/viewtopic.php?t=1001"


def test_canonicalize_url_strips_tracking_and_orders_params():
    url1 = "https://example-forum.org/forum/viewtopic.php?utm_source=tg&t=1001&ref=123"
    url2 = "https://example-forum.org/forum/viewtopic.php?t=1001"
    assert canonicalize_url(url1) == canonicalize_url(url2)
    assert canonicalize_url(url1) == "https://example-forum.org/forum/viewtopic.php?t=1001"


def test_extract_topic_id():
    assert extract_topic_id("https://example-forum.org/forum/viewtopic.php?t=12345") == "12345"
    assert extract_topic_id("https://example.com/threads/my-topic-9988/") == "9988"
    assert extract_topic_id("https://example.com/viewtopic.php?id=777") == "777"
    assert extract_topic_id("https://example.com/unknown/path") is None


def test_text_cleaning_and_entities():
    raw = "  Big&nbsp;Buck&amp;Bunny  \n\t Remaster &quot;HDR&quot;  "
    cleaned = clean_text(raw)
    assert cleaned == 'Big Buck&Bunny Remaster "HDR"'


def test_compute_sha256():
    h1 = compute_sha256("test-content")
    h2 = compute_sha256("test-content")
    h3 = compute_sha256("different-content")
    assert h1 == h2
    assert h1 != h3
    assert len(h1) == 64
