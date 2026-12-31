"""Acceptance tests for database Page entity persistence and content hashing."""

import hashlib
from app.database.database import init_db, get_session_factory
from app.database.repository import Repository
from app.database.models import Page


def test_record_page_persistence():
    """Verify that pages visited during crawling are stored in SQLite with hashes and status codes."""
    init_db()
    session_factory = get_session_factory()

    url = "https://example.com/forum/viewforum.php?f=1"
    content = b"<html><body>Sample Forum Listing Page</body></html>"
    content_hash = hashlib.sha256(content).hexdigest()

    with session_factory() as session:
        repo = Repository(session)
        site = repo.get_or_create_website("example.com", "https://example.com", "Generic")
        job = repo.create_job(site.id, url)

        page = repo.record_page(
            job_id=job.id,
            url=url,
            page_type="listing",
            http_status=200,
            content_hash=content_hash,
            byte_size=len(content),
        )

        assert page.id is not None
        assert page.website_id == site.id
        assert page.url == url
        assert page.page_type == "listing"
        assert page.http_status == 200
        assert page.content_hash == content_hash
        assert page.byte_size == len(content)

    # Re-query in fresh session
    with session_factory() as session:
        stored = session.query(Page).filter_by(url=url).first()
        assert stored is not None
        assert stored.content_hash == content_hash
        assert stored.http_status == 200
