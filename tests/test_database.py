"""Unit tests for SQLite repository, upserts, indexing, and sorting."""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.database.database import init_db
from app.database.models import Base
from app.database.repository import Repository


@pytest.fixture
def repo():
    engine = create_engine("sqlite:///:memory:")
    init_db(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    yield Repository(session)
    session.close()


def test_website_and_job_creation(repo):
    site = repo.get_or_create_website("example.com", "https://example.com/forum", "Example")
    assert site.id is not None
    assert site.domain == "example.com"

    job = repo.create_job(site.id, "https://example.com/forum/viewforum.php?f=1")
    assert job.id is not None
    assert job.status == "RUNNING"

    repo.update_job_status(job.id, "COMPLETED")
    updated = repo.get_job(job.id)
    assert updated.status == "COMPLETED"
    assert updated.finished_at is not None


def test_topic_upsert_and_numeric_sorting(repo):
    site = repo.get_or_create_website("example.com", "https://example.com/forum")

    # Insert 3 topics with different sizes
    repo.upsert_topic(
        website_id=site.id,
        canonical_url="https://example.com/topic1",
        url="https://example.com/topic1",
        external_id="1",
        title="Topic Small",
        torrent_size_text="500 MB",
        torrent_size_bytes=500 * 1024 * 1024,
    )

    repo.upsert_topic(
        website_id=site.id,
        canonical_url="https://example.com/topic2",
        url="https://example.com/topic2",
        external_id="2",
        title="Topic Huge",
        torrent_size_text="18.42 GB",
        torrent_size_bytes=int(18.42 * 1024**3),
    )

    repo.upsert_topic(
        website_id=site.id,
        canonical_url="https://example.com/topic3",
        url="https://example.com/topic3",
        external_id="3",
        title="Topic Medium",
        torrent_size_text="7.82 GB",
        torrent_size_bytes=int(7.82 * 1024**3),
    )

    # Test sorting descending by size
    topics, total = repo.query_topics(website_id=site.id, sort_by="torrent_size_bytes", sort_asc=False)
    assert total == 3
    assert topics[0].title == "Topic Huge"
    assert topics[1].title == "Topic Medium"
    assert topics[2].title == "Topic Small"

    # Test filtering by minimum size (greater than 1 GB)
    one_gb = 1024**3
    filtered, f_total = repo.query_topics(website_id=site.id, min_size_bytes=one_gb)
    assert f_total == 2
    assert all(t.torrent_size_bytes >= one_gb for t in filtered)

    # Test search by keyword
    search_res, s_total = repo.query_topics(website_id=site.id, query="Huge")
    assert s_total == 1
    assert search_res[0].title == "Topic Huge"


def test_idempotent_topic_upsert(repo):
    site = repo.get_or_create_website("example.com", "https://example.com/forum")

    # Initial insert
    t1 = repo.upsert_topic(
        website_id=site.id,
        canonical_url="https://example.com/topic1",
        url="https://example.com/topic1",
        external_id="100",
        title="Original Title",
        status="INDEXED",
    )
    first_seen = t1.first_seen

    # Second crawl update (e.g. enrichment)
    t2 = repo.upsert_topic(
        website_id=site.id,
        canonical_url="https://example.com/topic1",
        url="https://example.com/topic1",
        external_id="100",
        title="Updated Enriched Title",
        torrent_size_text="2.5 GB",
        torrent_size_bytes=int(2.5 * 1024**3),
        status="ENRICHED",
    )

    # Must be same row, updated title, preserved first_seen
    assert t1.id == t2.id
    assert t2.title == "Updated Enriched Title"
    assert t2.torrent_size_bytes == int(2.5 * 1024**3)
    assert t2.status == "ENRICHED"
    assert t2.first_seen == first_seen


def test_fts5_full_text_search(repo):
    site = repo.get_or_create_website("example.com", "https://example.com/forum")

    repo.upsert_topic(
        website_id=site.id,
        canonical_url="https://example.com/topic1",
        url="https://example.com/topic1",
        title="Big Buck Bunny 4K HDR Remaster",
        author="BlenderFoundation",
        category="OpenMovies",
    )

    repo.upsert_topic(
        website_id=site.id,
        canonical_url="https://example.com/topic2",
        url="https://example.com/topic2",
        title="Sintel Open Source Animation Film",
        author="DurianTeam",
        category="OpenMovies",
    )

    # Exact phrase search
    res1, count1 = repo.query_topics(website_id=site.id, query='"Big Buck Bunny"')
    assert count1 == 1
    assert res1[0].title.startswith("Big Buck Bunny")

    # Prefix search (e.g. "Anim*" matching Animation)
    res2, count2 = repo.query_topics(website_id=site.id, query="Anim")
    assert count2 == 1
    assert "Sintel" in res2[0].title

    # Author search
    res3, count3 = repo.query_topics(website_id=site.id, query="BlenderFoundation")
    assert count3 == 1
    assert "Bunny" in res3[0].title
