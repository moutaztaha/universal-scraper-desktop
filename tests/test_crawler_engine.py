"""Unit tests for CrawlerEngine components, pagination limits, and anomaly guards."""

from pathlib import Path
from scrapling import Selector
from app.crawler.pagination import PaginationTracker
from app.crawler.throttling import Throttler
from app.profiles.loader import ProfileLoader
from app.adapters.generic import GenericProfileAdapter

FIXTURES_DIR = Path(__file__).parent / "fixtures"


def test_pagination_tracker_loop_guard():
    tracker = PaginationTracker(max_pages=3)
    url1 = "https://example.com/forum?page=1"
    url2 = "https://example.com/forum?page=2"
    url3 = "https://example.com/forum?page=3"
    url4 = "https://example.com/forum?page=4"

    assert tracker.should_visit(url1) is True
    tracker.mark_visited(url1)

    # Re-visiting url1 must be blocked
    assert tracker.should_visit(url1) is False

    assert tracker.should_visit(url2) is True
    tracker.mark_visited(url2)

    assert tracker.should_visit(url3) is True
    tracker.mark_visited(url3)

    # Reaching max_pages (3) must block url4
    assert tracker.should_visit(url4) is False


def test_throttler_backoff_calculation():
    b1 = Throttler.calculate_backoff(1, base_factor=2.0)
    b2 = Throttler.calculate_backoff(2, base_factor=2.0)
    b3 = Throttler.calculate_backoff(3, base_factor=2.0)

    # Exponential increase
    assert b1 < b2 < b3
    assert b3 < 60.0


def test_engine_listing_sample():
    loader = ProfileLoader()
    profile = loader.get_profile("SampleForum")
    adapter = GenericProfileAdapter(profile)

    html_content = (FIXTURES_DIR / "listing_page.html").read_text(encoding="utf-8")
    selector = Selector(html_content)

    topics, next_page = adapter.extract_listing(selector, "https://example-forum.org/forum/viewforum.php?f=508")
    assert len(topics) == 3
    assert next_page is not None


def test_engine_first_topics_enrichment(monkeypatch):
    from app.crawler.engine import CrawlerEngine

    loader = ProfileLoader()
    profile = loader.get_profile("SampleForum")
    adapter = GenericProfileAdapter(profile)
    engine = CrawlerEngine(adapter=adapter, profile=profile, job_id=0)

    listing_html = (FIXTURES_DIR / "listing_page.html").read_text(encoding="utf-8")
    topic_html = (FIXTURES_DIR / "topic_page.html").read_text(encoding="utf-8")

    def mock_fetch(url):
        if "viewforum.php" in url:
            return Selector(listing_html)
        else:
            return Selector(topic_html)

    monkeypatch.setattr(engine, "fetch_url", mock_fetch)

    result = engine.test_first_topics("https://example-forum.org/forum/viewforum.php?f=508", count=2)
    assert result["topics_count"] == 3
    assert len(result["tested_topics"]) == 2
    assert result["tested_topics"][0]["title"] == "Big Buck Bunny UHD Remaster (2026) HDR"
    assert result["tested_topics"][0]["torrent_size_text"] == "18.42 GB"
    assert result["tested_topics"][0]["images_found"] == 3
