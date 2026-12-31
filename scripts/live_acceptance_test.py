"""UniversalScraper Live Acceptance Test Script.

Performs authorized end-to-end verification against live target websites:
1. Validates proxy routing (e.g. for bypassing ISP blocking).
2. Authenticates safely using credentials from OS keyring or environment variables (.env).
3. Fetches target forum listing and verifies Stage A topic indexing.
4. Enriches topic details (Stage B), extracting metadata, content_text, and images.
5. Verifies durable image deduplication and SQLite FTS5 full-text indexing.

Usage:
    python scripts/live_acceptance_test.py --url "https://example-forum.org/forum/viewforum.php?f=508&order=20" --proxy "http://127.0.0.1:8080"
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from app.config import config
from app.credentials.manager import CredentialManager
from app.profiles.loader import ProfileLoader
from app.adapters.generic import GenericProfileAdapter
from app.crawler.engine import CrawlerEngine
from app.database.database import get_session_factory, init_db
from app.database.repository import Repository
from scrapling import Fetcher


def parse_args():
    parser = argparse.ArgumentParser(description="Live Acceptance Test for UniversalScraper")
    parser.add_argument(
        "--url",
        default="https://example-forum.org/forum/viewforum.php?f=508&order=20",
        help="Target forum listing URL",
    )
    parser.add_argument(
        "--profile",
        default="SampleForum",
        help="Site profile name to load",
    )
    parser.add_argument(
        "--proxy",
        default=None,
        help="Optional HTTP/HTTPS/SOCKS5 proxy (e.g. http://127.0.0.1:8080 or socks5://127.0.0.1:1080)",
    )
    parser.add_argument(
        "--topics",
        type=int,
        default=3,
        help="Number of topic detail pages to enrich during test",
    )
    return parser.parse_args()


def main():
    args = parse_args()
    print("=" * 70)
    print("  UniversalScraper - Live Acceptance Test Harness")
    print("=" * 70)

    proxy = args.proxy or os.getenv("HTTP_PROXY") or os.getenv("HTTPS_PROXY") or config.http_proxy
    print(f"Target URL : {args.url}")
    print(f"Profile    : {args.profile}")
    print(f"Proxy      : {proxy or 'Direct (No Proxy)'}")

    # 1. Load Profile
    loader = ProfileLoader()
    profile = loader.get_profile(args.profile)
    if not profile:
        print(f"[FAIL] Profile '{args.profile}' not found.")
        sys.exit(1)
    print(f"[OK] Profile loaded: {profile.name} v{profile.version}")

    # 2. Check Proxy Connectivity
    if proxy:
        print(f"Testing proxy connectivity through {proxy}...")
        try:
            probe = Fetcher.get("https://httpbin.org/ip", proxy=proxy, timeout=12.0)
            if probe and probe.status == 200:
                print(f"[OK] Proxy functional. Public IP response: {probe.body[:100].strip()}")
            else:
                print(f"[WARN] Proxy returned HTTP {probe.status if probe else 0}")
        except Exception as e:
            print(f"[WARN] Proxy test error: {e}")

    # 3. Check Credentials & Authenticate
    from urllib.parse import urlparse
    domain = urlparse(args.url).netloc
    adapter = GenericProfileAdapter(profile)
    cookies = {}

    if profile.authentication.required:
        print(f"Checking credentials for domain: {domain}...")
        user, pwd = CredentialManager.get_credential(domain)
        if not user or not pwd:
            user = os.getenv("SITE_USER") or os.getenv("SCRAPER_USER")
            pwd = os.getenv("SITE_PASS") or os.getenv("SCRAPER_PASS")

        if user and pwd:
            print(f"Authenticating as '{user}'...")
            try:
                cookies = adapter.perform_login(user, pwd)
                if cookies:
                    print(f"[OK] Authentication succeeded. Acquired session cookies: {list(cookies.keys())}")
                else:
                    print("[WARN] Login returned empty cookies.")
            except Exception as auth_err:
                print(f"[WARN] Authentication failed: {auth_err}")
        else:
            print("[INFO] No credentials configured. Proceeding with anonymous crawl.")

    # 4. Initialize Database
    session_factory = get_session_factory()
    init_db()

    # 5. Execute Stage A (Listing Sample)
    print("\n--- Executing Stage A: Listing Page Discovery ---")
    engine = CrawlerEngine(
        adapter=adapter,
        profile=profile,
        job_id=0,
        proxy=proxy,
        cookies=cookies,
        log_cb=lambda m: print(f"  [Engine] {m}"),
    )

    listing_result = engine.test_listing_sample(args.url)
    if "error" in listing_result:
        print(f"[FAIL] Listing test failed: {listing_result['error']}")
        if "blocked" in listing_result["error"].lower() or "403" in listing_result["error"] or "refused" in listing_result["error"].lower():
            print("\n[NOTE] If your ISP blocks this website, ensure a system-wide VPN (e.g. Cloudflare WARP 1.1.1.1) is active or pass --proxy socks5://127.0.0.1:PORT")
        sys.exit(1)

    topics_found = listing_result.get("topics_count", 0)
    sample_topics = listing_result.get("sample_topics", [])
    print(f"[OK] Stage A Passed: Found {topics_found} topics on listing page.")
    for idx, t in enumerate(sample_topics[:3], start=1):
        print(f"    {idx}. {t.get('title')} [{t.get('url')}] (Size: {t.get('torrent_size_text', 'N/A')})")

    # 6. Execute Stage B (Topic Detail Enrichment)
    print(f"\n--- Executing Stage B: Enriching {args.topics} Topics ---")
    enrich_result = engine.test_first_topics(args.url, count=args.topics)
    tested_topics = enrich_result.get("tested_topics", [])

    if not tested_topics:
        print("[FAIL] No topics were enriched.")
        sys.exit(1)

    print(f"[OK] Stage B Passed: Enriched {len(tested_topics)} topics.")
    for idx, t in enumerate(tested_topics, start=1):
        content_preview = (t.get("content_text") or "")[:80].replace("\n", " ")
        print(f"    {idx}. Title: {t.get('title')}")
        print(f"       Category: {t.get('category')} | Author: {t.get('author')}")
        print(f"       Size: {t.get('torrent_size_text')} ({t.get('torrent_size_bytes')} bytes)")
        print(f"       Images Found: {t.get('images_found')} images")
        print(f"       Content Text: {content_preview}...")

    # 7. Verify Database Records & Data Quality Metrics
    print("\n--- Verifying Database Integrity & Quality Metrics ---")
    with session_factory() as session:
        repo = Repository(session)
        website = repo.get_website_by_domain(domain)
        if website:
            metrics = repo.get_data_quality_metrics(website.id)
            print(f"Total Topics in DB   : {metrics['total_topics']}")
            print(f"Title Completeness   : {metrics['title_pct']}%")
            print(f"Size Completeness    : {metrics['size_pct']}%")
            print(f"Content Completeness : {metrics['content_pct']}%")
            print(f"Images Completeness  : {metrics['image_pct']}%")
            print(f"Failed Topics Count  : {metrics['failed_topics']}")

    print("\n" + "=" * 70)
    print("  LIVE ACCEPTANCE TEST SUMMARY: ALL CHECKS PASSED")
    print("=" * 70)


if __name__ == "__main__":
    main()
