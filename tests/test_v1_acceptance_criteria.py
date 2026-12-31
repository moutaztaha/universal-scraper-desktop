"""Comprehensive automated tests for Version 1 Acceptance Criteria:
- Cross-restart durable image deduplication
- Full-text search over Topic.content_text in SQLite FTS5
- Precise retry of FAILED topics
- Topic cursor persistence in checkpoints
- Accurate Page-level SUCCESS/FAILED recording
- Data quality metrics calculation
"""

import os
import io
import pytest
from unittest.mock import MagicMock, patch
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from PIL import Image as PILImage

from app.database.models import Base, Website, CrawlJob, Topic, Image, Page
from app.database.database import init_db
from app.database.repository import Repository
from app.storage.images import ImageStorageService
from app.crawler.engine import CrawlerEngine
from app.profiles.loader import ProfileLoader


@pytest.fixture
def test_db_session(tmp_path):
    db_file = tmp_path / "test_v1.db"
    db_url = f"sqlite:///{db_file}"
    engine = create_engine(db_url, echo=False)
    Base.metadata.create_all(bind=engine)
    init_db(engine)

    Session = sessionmaker(bind=engine)
    session = Session()
    yield session, engine, tmp_path
    session.close()


def test_durable_image_deduplication_across_instances(test_db_session):
    session, engine, tmp_path = test_db_session
    repo = Repository(session)
    website = repo.get_or_create_website("example.com", "https://example.com", "Generic")
    topic = repo.upsert_topic(website_id=website.id, canonical_url="https://example.com/t1", title="Topic 1", url="https://example.com/t1")

    # Create a real JPEG image in memory
    img_byte_arr = io.BytesIO()
    im = PILImage.new("RGB", (100, 100), color="red")
    im.save(img_byte_arr, format="JPEG")
    fake_image_bytes = img_byte_arr.getvalue()

    storage_dir = tmp_path / "images"
    thumb_dir = tmp_path / "thumbs"

    # Instance 1 downloads the image
    service1 = ImageStorageService(images_dir=storage_dir, thumbnails_dir=thumb_dir)
    with patch("scrapling.Fetcher.get") as mock_get:
        mock_resp = MagicMock()
        mock_resp.status = 200
        mock_resp.body = fake_image_bytes
        mock_resp.headers = {"Content-Type": "image/jpeg"}
        mock_get.return_value = mock_resp

        meta1 = service1.download_image("https://example.com/img.jpg", "example.com", "t1", 1)
        assert meta1 is not None
        assert os.path.exists(meta1["local_path"])

        # Save to DB
        repo.upsert_image(
            topic_id=topic.id,
            source_url=meta1["source_url"],
            local_path=meta1["local_path"],
            thumbnail_path=meta1["thumbnail_path"],
            filename=meta1["filename"],
            mime_type=meta1["mime_type"],
            width=meta1["width"],
            height=meta1["height"],
            file_size=meta1["file_size"],
            sha256=meta1["sha256"],
            download_status="DOWNLOADED",
        )

    # Instance 2 (simulating fresh application launch - empty in-memory caches)
    service2 = ImageStorageService(images_dir=storage_dir, thumbnails_dir=thumb_dir)
    assert len(service2._hash_to_path) == 0

    with patch("app.database.database.get_session_factory", return_value=sessionmaker(bind=engine)):
        with patch("scrapling.Fetcher.get") as mock_get_2:
            # Re-download attempt of the identical image from a different URL or same URL
            mock_resp_2 = MagicMock()
            mock_resp_2.status = 200
            mock_resp_2.body = fake_image_bytes
            mock_resp_2.headers = {"Content-Type": "image/jpeg"}
            mock_get_2.return_value = mock_resp_2

            meta2 = service2.download_image("https://example.com/img_duplicate.jpg", "example.com", "t2", 1)
            assert meta2 is not None
            # Durable dedup: local_path must be identical to meta1
            assert meta2["local_path"] == meta1["local_path"]
            assert meta2["sha256"] == meta1["sha256"]
            assert meta2["download_status"] == "DEDUPLICATED"


def test_fts5_content_text_search(test_db_session):
    session, engine, tmp_path = test_db_session
    repo = Repository(session)
    website = repo.get_or_create_website("example.com", "https://example.com", "Generic")

    repo.upsert_topic(
        website_id=website.id,
        canonical_url="https://example.com/t100",
        title="Unrelated Header Title",
        url="https://example.com/t100",
        content_text="SpecialKeywordAlpha detailed description about rare vintage recording",
    )
    repo.upsert_topic(
        website_id=website.id,
        canonical_url="https://example.com/t101",
        title="Another Random Item",
        url="https://example.com/t101",
        content_text="Regular description without the token",
    )

    # Search for SpecialKeywordAlpha in FTS5
    results, total = repo.query_topics(website_id=website.id, query="SpecialKeywordAlpha")
    assert total == 1
    assert results[0].url == "https://example.com/t100"
    assert "SpecialKeywordAlpha" in results[0].content_text


def test_precise_retry_failed_topics(test_db_session):
    session, engine, tmp_path = test_db_session
    repo = Repository(session)
    website = repo.get_or_create_website("example.com", "https://example.com", "Generic")

    # Topic 1: Enriched successfully
    t1 = repo.upsert_topic(website.id, "https://example.com/t1", "Topic 1", "https://example.com/t1", status="ENRICHED")
    # Topic 2: Failed
    t2 = repo.upsert_topic(website.id, "https://example.com/t2", "Topic 2", "https://example.com/t2", status="INDEXED")
    repo.mark_topic_failed(t2.id, "Timeout loading page")
    # Topic 3: Indexed but not enriched yet
    t3 = repo.upsert_topic(website.id, "https://example.com/t3", "Topic 3", "https://example.com/t3", status="INDEXED")

    # Query with status=["FAILED", "INDEXED"] as used in retry mode
    retry_topics, count = repo.query_topics(website.id, status=["FAILED", "INDEXED"])
    assert count == 2
    statuses = {t.status for t in retry_topics}
    assert statuses == {"FAILED", "INDEXED"}
    assert t1.id not in [t.id for t in retry_topics]


def test_topic_cursor_in_checkpoint_resumption(tmp_path):
    loader = ProfileLoader()
    profiles = loader.load_all_profiles()
    profile = profiles.get("Generic") or list(profiles.values())[0]

    adapter = MagicMock()
    engine = CrawlerEngine(adapter=adapter, profile=profile, job_id=42)

    engine.checkpoint_file = tmp_path / "chk_42.json"
    engine.start_url = "https://example.com/forum"
    engine.last_processed_topic_id = 999
    engine.pages_processed = 5
    engine.topics_processed = 12

    engine.save_checkpoint("ENRICH", mode="all")

    # Re-instantiate engine to simulate app restart
    engine2 = CrawlerEngine(adapter=adapter, profile=profile, job_id=42)
    engine2.checkpoint_file = tmp_path / "chk_42.json"
    loaded = engine2.load_checkpoint()

    assert loaded is not None
    assert loaded["last_processed_topic_id"] == 999
    assert loaded["topics_processed"] == 12


def test_accurate_page_persistence_status(test_db_session):
    session, engine, tmp_path = test_db_session
    repo = Repository(session)
    website = repo.get_or_create_website("example.com", "https://example.com", "Generic")
    job = repo.create_job(website.id, "https://example.com")

    # Successful page
    p_ok = repo.record_page(url="https://example.com/page1", job_id=job.id, page_type="listing", http_status=200, content_hash="hash1", byte_size=1024)
    assert p_ok.status == "SUCCESS"
    assert p_ok.http_status == 200
    assert p_ok.byte_size == 1024

    # HTTP 404 page
    p_err = repo.record_page(url="https://example.com/page404", job_id=job.id, page_type="topic", http_status=404, error_message="Not Found")
    assert p_err.status == "FAILED"
    assert p_err.http_status == 404
    assert p_err.error_message == "Not Found"

    # Network error (status 0)
    p_net = repo.record_page(url="https://example.com/down", job_id=job.id, page_type="topic", http_status=0, error_message="Connection timed out")
    assert p_net.status == "FAILED"
    assert p_net.http_status == 0
    assert "timed out" in p_net.error_message


def test_data_quality_metrics_calculation(test_db_session):
    session, engine, tmp_path = test_db_session
    repo = Repository(session)
    website = repo.get_or_create_website("example.com", "https://example.com", "Generic")

    # Create 4 topics with varying completeness
    t1 = repo.upsert_topic(
        website.id, "https://example.com/1", "Complete Title", "https://example.com/1",
        torrent_size_bytes=1000, content_text="Some text", status="ENRICHED"
    )
    repo.upsert_image(t1.id, "https://example.com/1.jpg", "/tmp/1.jpg", "/tmp/1_thumb.jpg", "1.jpg", "image/jpeg", 100, 100, 500, "h1")

    t2 = repo.upsert_topic(
        website.id, "https://example.com/2", "Title 2", "https://example.com/2",
        torrent_size_bytes=2000, content_text=None, status="ENRICHED"
    )

    t3 = repo.upsert_topic(
        website.id, "https://example.com/3", "Title 3", "https://example.com/3",
        torrent_size_bytes=None, content_text="Text only", status="INDEXED"
    )

    t4 = repo.upsert_topic(
        website.id, "https://example.com/4", "Title 4", "https://example.com/4",
        status="FAILED"
    )

    metrics = repo.get_data_quality_metrics(website.id)
    assert metrics["total_topics"] == 4
    assert metrics["title_completeness_pct"] == 100.0
    assert metrics["size_completeness_pct"] == 50.0  # 2 of 4 have sizes
    assert metrics["content_completeness_pct"] == 50.0  # 2 of 4 have content
    assert metrics["images_completeness_pct"] == 25.0  # 1 of 4 has images
    assert metrics["failed_topics_count"] == 1
    assert metrics["failed_pct"] == 25.0
