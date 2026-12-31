"""Unit tests for listing and topic extraction using Scrapling and SiteProfile."""

from pathlib import Path
from scrapling import Selector
from app.profiles.loader import ProfileLoader
from app.adapters.generic import GenericProfileAdapter

FIXTURES_DIR = Path(__file__).parent / "fixtures"


def test_listing_extraction_with_sample_forum_profile():
    html_content = (FIXTURES_DIR / "listing_page.html").read_text(encoding="utf-8")
    selector = Selector(html_content)

    loader = ProfileLoader()
    profile = loader.get_profile("SampleForum")
    assert profile is not None

    adapter = GenericProfileAdapter(profile)
    current_url = "https://example-forum.org/forum/viewforum.php?f=508&order=20"
    topics, next_page = adapter.extract_listing(selector, current_url)

    assert len(topics) == 3

    # Check topic 1
    t1 = topics[0]
    assert "Big Buck Bunny" in t1["title"]
    assert t1["external_id"] == "1001"
    assert t1["torrent_size_text"] == "18.42 GB"
    assert t1["torrent_size_bytes"] == int(18.42 * 1024**3)

    # Check topic 2 (Cyrillic comma size)
    t2 = topics[1]
    assert "Sintel Animation" in t2["title"]
    assert t2["external_id"] == "1002"
    assert t2["torrent_size_text"] == "7.82 GB"
    assert t2["torrent_size_bytes"] == int(7.82 * 1024**3)

    # Check next page link
    assert next_page is not None
    assert "start=50" in next_page


def test_topic_extraction_with_sample_forum_profile():
    html_content = (FIXTURES_DIR / "topic_page.html").read_text(encoding="utf-8")
    selector = Selector(html_content)

    loader = ProfileLoader()
    profile = loader.get_profile("SampleForum")
    adapter = GenericProfileAdapter(profile)

    topic_url = "https://example-forum.org/forum/viewtopic.php?t=1001"
    data = adapter.extract_topic(selector, topic_url)

    assert data["title"] == "Big Buck Bunny UHD Remaster (2026) HDR"
    assert data["torrent_size_text"] == "18.42 GB"
    assert data["torrent_size_bytes"] == int(18.42 * 1024**3)
    assert data["author"] == "AuthorAlpha"
    assert data["category"] == "Media Releases"
    assert data["video_quality"] == "DVDRip"
    assert data["video_specs"] == "Xvid 696x464 29.97fps 1873kbps [Video 0]"
    assert data["cover_image_url"] == "https://images.example.com/cover1001.jpg"
    assert len(data["image_urls"]) == 3
    assert "https://images.example.com/cover1001.jpg" in data["image_urls"]
