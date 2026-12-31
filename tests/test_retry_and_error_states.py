"""Acceptance tests for retry exponential backoff and accurate error state transitions."""

from scrapling import Selector
from app.crawler.throttling import Throttler
from app.database.database import init_db, get_session_factory
from app.database.repository import Repository
from app.profiles.loader import ProfileLoader
from app.adapters.generic import GenericProfileAdapter
from app.crawler.engine import CrawlerEngine


def test_exponential_backoff_calculation():
    """Verify exponential backoff calculation increases properly with attempts."""
    delay_1 = Throttler.calculate_backoff(attempt=1, base_factor=2.0, max_delay=60.0)
    delay_2 = Throttler.calculate_backoff(attempt=2, base_factor=2.0, max_delay=60.0)
    delay_3 = Throttler.calculate_backoff(attempt=3, base_factor=2.0, max_delay=60.0)
    delay_large = Throttler.calculate_backoff(attempt=10, base_factor=2.0, max_delay=60.0)

    assert delay_1 >= 2.0
    assert delay_2 > delay_1
    assert delay_3 > delay_2
    assert delay_large <= 60.0


def test_error_state_partial_status():
    """Verify that a crawl with some errors finalizes as PARTIAL rather than false COMPLETED."""
    init_db()
    loader = ProfileLoader()
    profile = loader.get_profile("Generic")
    adapter = GenericProfileAdapter(profile)

    job_id = 777
    session_factory = get_session_factory()
    with session_factory() as session:
        repo = Repository(session)
        site = repo.get_or_create_website("example.com", "https://example.com/forum", profile.name)
        job = repo.create_job(site.id, "https://example.com/forum")
        job.id = job_id
        session.commit()

    engine = CrawlerEngine(adapter=adapter, profile=profile, job_id=job_id)
    engine.start_url = "https://example.com/forum"
    engine.topics_discovered = 10
    engine.topics_processed = 8
    engine.errors_count = 2

    engine._finalize_job()

    with session_factory() as session:
        repo = Repository(session)
        final_job = repo.get_job(job_id)
        assert final_job.status == "PARTIAL"


def test_error_state_failed_status_when_no_topics():
    """Verify that a fatal crawl with zero items extracted and errors records FAILED."""
    init_db()
    loader = ProfileLoader()
    profile = loader.get_profile("Generic")
    adapter = GenericProfileAdapter(profile)

    job_id = 666
    session_factory = get_session_factory()
    with session_factory() as session:
        repo = Repository(session)
        site = repo.get_or_create_website("example.com", "https://example.com/forum", profile.name)
        job = repo.create_job(site.id, "https://example.com/forum")
        job.id = job_id
        session.commit()

    engine = CrawlerEngine(adapter=adapter, profile=profile, job_id=job_id)
    engine.start_url = "https://example.com/forum"
    engine.topics_discovered = 0
    engine.topics_processed = 0
    engine.errors_count = 1

    engine._finalize_job()

    with session_factory() as session:
        repo = Repository(session)
        final_job = repo.get_job(job_id)
        assert final_job.status == "FAILED"
