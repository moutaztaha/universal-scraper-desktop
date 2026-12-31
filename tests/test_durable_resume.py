"""Acceptance tests for durable checkpointing, crash recovery, and resume."""

import json
from pathlib import Path
from scrapling import Selector
from app.config import config
from app.database.database import init_db, get_session_factory
from app.database.repository import Repository
from app.profiles.loader import ProfileLoader
from app.adapters.generic import GenericProfileAdapter
from app.crawler.engine import CrawlerEngine
from app.crawler.job_manager import JobManager


def test_checkpoint_serialization_and_recovery(tmp_path, monkeypatch):
    """Test that crawl state is reliably written to disk and can be restored."""
    monkeypatch.setattr(config, "data_dir", tmp_path)
    init_db()

    loader = ProfileLoader()
    profile = loader.get_profile("Generic")
    adapter = GenericProfileAdapter(profile)

    job_id = 999
    engine = CrawlerEngine(adapter=adapter, profile=profile, job_id=job_id)
    engine.start_url = "https://example.com/forum"
    engine.pagination_tracker.mark_visited("https://example.com/forum?page=1")
    engine.pagination_tracker.mark_visited("https://example.com/forum?page=2")
    engine.pages_processed = 2
    engine.topics_discovered = 40
    engine.topics_processed = 15

    # 1. Save checkpoint
    chk_path = engine.save_checkpoint(stage="INDEX", current_listing_url="https://example.com/forum?page=3", mode="all")
    assert chk_path.exists()

    with open(chk_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    assert data["job_id"] == 999
    assert data["stage"] == "INDEX"
    assert data["current_listing_url"] == "https://example.com/forum?page=3"
    assert "https://example.com/forum?page=1" in data["visited_urls"]
    assert "https://example.com/forum?page=2" in data["visited_urls"]
    assert data["topics_discovered"] == 40
    assert data["topics_processed"] == 15

    # 2. Simulate complete engine reconstruction after crash/restart
    new_engine = CrawlerEngine(adapter=adapter, profile=profile, job_id=job_id)
    loaded = new_engine.load_checkpoint()
    assert loaded is not None
    assert loaded["job_id"] == 999
    assert loaded["current_listing_url"] == "https://example.com/forum?page=3"


def test_resume_does_not_duplicate_visited_pages(tmp_path, monkeypatch):
    """Test that resume skips previously visited listing URLs and proceeds to remaining work."""
    monkeypatch.setattr(config, "data_dir", tmp_path)
    init_db()

    loader = ProfileLoader()
    profile = loader.get_profile("Generic")
    adapter = GenericProfileAdapter(profile)

    job_id = 888
    session_factory = get_session_factory()
    with session_factory() as session:
        repo = Repository(session)
        site = repo.get_or_create_website("example.com", "https://example.com/forum", profile.name)
        job = repo.create_job(site.id, "https://example.com/forum")
        job.id = job_id
        session.commit()

    engine = CrawlerEngine(adapter=adapter, profile=profile, job_id=job_id)
    engine.start_url = "https://example.com/forum"

    # Mock page 1 and page 2 HTML
    page_2_html = """
    <html><body>
        <div class="topic-row"><a href="/t/3" class="topictitle">Topic 3</a></div>
    </body></html>
    """
    topic_html = """
    <html><body><h1 class="maintitle">Topic 3 Title</h1></body></html>
    """

    visited = []
    def mock_fetch(url, page_type="listing"):
        visited.append(url)
        if "page=2" in url:
            return Selector(page_2_html, url=url)
        return Selector(topic_html, url=url)

    engine.fetch_url = mock_fetch

    # Simulate checkpoint saved after page 1
    chk_data = {
        "job_id": job_id,
        "mode": "all",
        "stage": "INDEX",
        "start_url": "https://example.com/forum",
        "current_listing_url": "https://example.com/forum?page=2",
        "visited_urls": ["https://example.com/forum?page=1"],
        "pages_discovered": 1,
        "pages_processed": 1,
        "topics_discovered": 2,
        "topics_processed": 0,
        "images_downloaded": 0,
        "errors_count": 0,
    }

    engine.resume(chk_data)

    # Verify that page 1 was skipped (never fetched again)
    assert "https://example.com/forum?page=1" not in visited
    assert "https://example.com/forum?page=2" in visited
    assert engine.pages_processed == 2
