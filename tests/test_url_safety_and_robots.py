"""Acceptance tests for URL safety enforcement and robots.txt compliance."""

from app.extractors.links import is_valid_crawl_url
from app.crawler.throttling import RobotsTxtManager


def test_url_scheme_validation():
    """Verify that only valid http and https URLs are permitted."""
    assert is_valid_crawl_url("https://example.com/forum") is True
    assert is_valid_crawl_url("http://example.com/topic?id=123") is True

    # Dangerous or invalid schemes
    assert is_valid_crawl_url("javascript:alert(1)") is False
    assert is_valid_crawl_url("file:///etc/passwd") is False
    assert is_valid_crawl_url("ftp://example.com/file.zip") is False
    assert is_valid_crawl_url("data:text/html;base64,PHNjcmlwdD4=") is False
    assert is_valid_crawl_url("") is False
    assert is_valid_crawl_url("mailto:test@example.com") is False


def test_robots_txt_compliance(monkeypatch):
    """Verify that robots.txt rules are accurately parsed and enforced."""
    robots_content = """User-agent: *
Disallow: /private/
Disallow: /admin/
Allow: /forum/
"""

    class MockResponse:
        status = 200
        text = robots_content

    from scrapling import Fetcher
    monkeypatch.setattr(Fetcher, "get", lambda *args, **kwargs: MockResponse())

    mgr = RobotsTxtManager(user_agent="UniversalScraper")

    assert mgr.can_fetch("https://example.com/forum/viewforum.php") is True
    assert mgr.can_fetch("https://example.com/private/secret.html") is False
    assert mgr.can_fetch("https://example.com/admin/settings") is False
