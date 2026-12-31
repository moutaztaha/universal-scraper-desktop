"""UniversalScraper Crawl Engine powered by Scrapling."""

from __future__ import annotations

import hashlib
import json
import logging
import time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse
from scrapling import Fetcher, DynamicFetcher, StealthyFetcher, Selector
from app.config import config
from app.database.database import get_session_factory
from app.database.repository import Repository
from app.crawler.events import CrawlProgressEvent, ProgressCallback, LogCallback
from app.crawler.throttling import Throttler, RobotsTxtManager
from app.crawler.pagination import PaginationTracker
from app.adapters.base import SiteAdapter
from app.adapters.registry import AdapterRegistry
from app.profiles.schema import SiteProfile
from app.storage.images import ImageStorageService
from app.storage.snapshots import SnapshotService
from app.extractors.links import canonicalize_url, is_valid_crawl_url, build_page_offset_url

logger = logging.getLogger("crawler")


class CrawlerEngine:
    """Core scraping and crawling engine using Scrapling and Site Profiles."""

    def __init__(
        self,
        adapter: SiteAdapter,
        profile: SiteProfile,
        job_id: int,
        progress_cb: Optional[ProgressCallback] = None,
        log_cb: Optional[LogCallback] = None,
        proxy: Optional[str] = None,
        cookies: Optional[Dict[str, str]] = None,
        checkpoint_file: Optional[Path] = None,
        use_brave: bool = False,
    ):
        self.adapter = adapter
        self.profile = profile
        self.job_id = job_id
        self.progress_cb = progress_cb
        self.log_cb = log_cb
        self.proxy = proxy or config.http_proxy
        self.cookies = cookies or {}
        self.checkpoint_file: Optional[Path] = Path(checkpoint_file) if checkpoint_file else None
        self.use_brave = use_brave
        self.brave_bridge = None
        if self.use_brave:
            from app.crawler.brave_bridge import BraveBridge
            self.brave_bridge = BraveBridge()

        ua = getattr(profile.options, "user_agent", None) or "UniversalScraper"
        delay = getattr(profile.options, "request_delay", 1.0) or 1.0
        self.throttler = Throttler(base_delay=delay)
        self.robots_mgr = RobotsTxtManager(user_agent=ua)
        self.pagination_tracker = PaginationTracker()
        self.image_storage = ImageStorageService()
        self.snapshot_service = SnapshotService()

        # State flags
        self.is_paused = False
        self.is_cancelled = False

        # Counters
        self.start_url: Optional[str] = None
        self.start_page: int = 1
        self.max_pages: Optional[int] = None
        self.pages_discovered = 0
        self.pages_processed = 0
        self.topics_discovered = 0
        self.topics_processed = 0
        self.images_downloaded = 0
        self.errors_count = 0
        self.last_processed_topic_id: Optional[int] = None
        self.processed_topic_ids: set[int] = set()

    @property
    def checkpoint_path(self) -> Path:
        """Single overridable path property for checkpoint persistence."""
        if self.checkpoint_file:
            return Path(self.checkpoint_file)
        return config.crawl_state_dir / f"job_{self.job_id}.json"

    def log(self, message: str) -> None:
        logger.info(message)
        if self.log_cb:
            self.log_cb(message)

    def emit_progress(self, status: str, stage: str, current_url: Optional[str] = None, msg: Optional[str] = None) -> None:
        event = CrawlProgressEvent(
            job_id=self.job_id,
            status=status,
            stage=stage,
            pages_discovered=self.pages_discovered,
            pages_processed=self.pages_processed,
            topics_discovered=self.topics_discovered,
            topics_processed=self.topics_processed,
            images_downloaded=self.images_downloaded,
            errors_count=self.errors_count,
            current_url=current_url,
            message=msg,
        )
        if self.progress_cb:
            self.progress_cb(event)

    def save_checkpoint(self, stage: str, current_listing_url: Optional[str] = None, mode: str = "all") -> Path:
        """Persist crawl state to disk and database for durable resume."""
        target_path = self.checkpoint_path
        target_path.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "job_id": self.job_id,
            "profile_name": self.profile.name,
            "mode": mode,
            "stage": stage,
            "start_url": self.start_url,
            "start_page": self.start_page,
            "max_pages": self.max_pages,
            "current_listing_url": current_listing_url,
            "visited_urls": list(self.pagination_tracker.visited_urls),
            "pages_discovered": self.pages_discovered,
            "pages_processed": self.pages_processed,
            "topics_discovered": self.topics_discovered,
            "topics_processed": self.topics_processed,
            "images_downloaded": self.images_downloaded,
            "errors_count": self.errors_count,
            "last_processed_topic_id": self.last_processed_topic_id,
            "processed_topic_ids": list(self.processed_topic_ids),
            "timestamp": time.time(),
        }
        with open(target_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)

        try:
            session_factory = get_session_factory()
            with session_factory() as session:
                repo = Repository(session)
                repo.update_job_checkpoint(self.job_id, str(target_path))
        except Exception as e:
            logger.debug("Could not record checkpoint in DB for job %s: %s", self.job_id, e)

        return target_path

    def load_checkpoint(self) -> Optional[Dict[str, Any]]:
        """Load crawl state from disk or database record."""
        target_path = self.checkpoint_path
        if not target_path.exists():
            try:
                session_factory = get_session_factory()
                with session_factory() as session:
                    repo = Repository(session)
                    job = repo.get_job(self.job_id)
                    if job and job.checkpoint_location:
                        candidate = Path(job.checkpoint_location)
                        if candidate.exists():
                            target_path = candidate
            except Exception as e:
                logger.debug("Could not query DB for checkpoint location: %s", e)

        if target_path.exists():
            try:
                with open(target_path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception as e:
                logger.error("Failed to load checkpoint %s: %s", target_path, e)
        return None

    def fetch_url(self, url: str, page_type: str = "listing") -> Optional[Selector]:
        """Fetch URL using Scrapling Fetcher with safe URL checks, robots.txt, retries, and page recording."""
        # 1. Strict URL scheme validation
        if not is_valid_crawl_url(url):
            self.log(f"Blocked invalid crawl URL (unsupported scheme or malformed): {url}")
            return None

        # 2. robots.txt check
        if self.profile.options.respect_robots_txt and not self.robots_mgr.can_fetch(url):
            self.log(f"URL disallowed by robots.txt: {url}")
            return None

        self.throttler.wait()

        mode = self.profile.options.browser_mode.lower()
        timeout = config.request_timeout
        session_factory = get_session_factory()

        for attempt in range(1, config.max_retries + 1):
            if self.is_cancelled:
                return None
            while self.is_paused:
                time.sleep(0.5)
                if self.is_cancelled:
                    return None

            try:
                if self.use_brave and self.brave_bridge:
                    res = self.brave_bridge.fetch_response(url, timeout_sec=timeout)
                elif mode in ("dynamic", "stealth"):
                    parsed = urlparse(url)
                    cookie_list = [
                        {"name": k, "value": v, "url": f"{parsed.scheme}://{parsed.netloc}/"}
                        for k, v in self.cookies.items()
                    ]
                    if mode == "dynamic":
                        res = DynamicFetcher.fetch(url, timeout=int(timeout * 1000), proxy=self.proxy, cookies=cookie_list or None)
                    else:
                        res = StealthyFetcher.fetch(url, timeout=int(timeout * 1000), proxy=self.proxy, cookies=cookie_list or None)
                else:
                    res = Fetcher.get(
                        url,
                        cookies=self.cookies,
                        proxy=self.proxy,
                        timeout=timeout,
                        follow_redirects=True,
                    )

                # Persist Page record into database
                body_text = ""
                if hasattr(res, "html_content") and res.html_content:
                    body_text = str(res.html_content)
                elif hasattr(res, "text") and res.text:
                    body_text = str(res.text)
                elif hasattr(res, "body") and res.body:
                    body_text = res.body.decode("utf-8", errors="replace") if isinstance(res.body, bytes) else str(res.body)
                content_bytes = body_text.encode("utf-8", errors="replace") if body_text else b""
                content_hash = hashlib.sha256(content_bytes).hexdigest() if content_bytes else None
                try:
                    with session_factory() as session:
                        repo = Repository(session)
                        repo.record_page(
                            job_id=self.job_id,
                            url=url,
                            page_type=page_type,
                            http_status=res.status,
                            content_hash=content_hash,
                            byte_size=len(content_bytes),
                        )
                except Exception as db_err:
                    logger.warning("Failed to record page for %s: %s", url, db_err)

                # Check for Cloudflare / CAPTCHA challenge markers
                body_sample = body_text[:2000]
                is_challenge = any(
                    sig in body_sample for sig in (
                        "challenges.cloudflare.com",
                        "cf-turnstile",
                        "g-recaptcha",
                        "hcaptcha",
                        "Just a moment...",
                        "Attention Required! | Cloudflare",
                        "ddos-guard",
                    )
                )
                if is_challenge:
                    self.log(f"CRAWL PAUSED: Website requires manual CAPTCHA / human verification at {url}")
                    self.is_paused = True
                    self.emit_progress("CHALLENGE_REQUIRED", "PAUSED", current_url=url, msg="Manual CAPTCHA or verification required.")
                    return None

                if res.status == 200:
                    return res
                elif res.status in (429, 500, 502, 503, 504):
                    backoff = Throttler.calculate_backoff(attempt)
                    self.log(f"HTTP {res.status} on {url}. Retrying in {backoff:.1f}s (Attempt {attempt}/{config.max_retries})")
                    time.sleep(backoff)
                else:
                    self.log(f"Permanent HTTP error {res.status} on {url}")
                    return None

            except Exception as e:
                backoff = Throttler.calculate_backoff(attempt)
                self.log(f"Network error on {url}: {e}. Retrying in {backoff:.1f}s (Attempt {attempt}/{config.max_retries})")
                if attempt >= config.max_retries:
                    # Auto-pause instead of failing out on connection loss
                    self.log(f"[Connection Lost] Unable to reach {url} after {config.max_retries} attempts ({e}).")
                    self.log("[Connection Lost] Auto-pausing crawl. Waiting for network / VPN connection to restore (or click Resume)...")
                    self.is_paused = True
                    self.emit_progress("PAUSED", "PAUSED", current_url=url, msg="Connection lost — waiting for network / VPN to reconnect...")
                    try:
                        with session_factory() as session:
                            repo = Repository(session)
                            repo.update_job_status(self.job_id, status="PAUSED")
                    except Exception:
                        pass

                    # Wait in pause loop until network connectivity returns or user resumes/cancels
                    while self.is_paused:
                        time.sleep(2.0)
                        if self.is_cancelled:
                            return None
                        if self._can_connect(url):
                            self.log("[Connection Restored] Network signal detected! Reconnecting and resuming crawl...")
                            if self.use_brave and self.brave_bridge:
                                try:
                                    self.brave_bridge.reconnect()
                                except Exception:
                                    pass
                            self.is_paused = False
                            self.emit_progress("RUNNING", "RUNNING", current_url=url, msg="Connection restored, resuming...")
                            try:
                                with session_factory() as session:
                                    repo = Repository(session)
                                    repo.update_job_status(self.job_id, status="RUNNING")
                            except Exception:
                                pass
                            return self.fetch_url(url, page_type=page_type)

                    # If the user clicked Resume manually in the GUI
                    if not self.is_cancelled:
                        self.log("[Resumed] Manually resumed by user. Retrying connection...")
                        if self.use_brave and self.brave_bridge:
                            try:
                                self.brave_bridge.reconnect()
                            except Exception:
                                pass
                        res = self.fetch_url(url, page_type=page_type)
                        if res is not None:
                            return res
                        # If still failing, keep paused rather than returning None and churning through topics
                        self.log("[Connection Check] Target still unreachable. Re-entering pause — check VPN/network and click Resume.")
                        self.is_paused = True
                        self.emit_progress("PAUSED", "PAUSED", current_url=url, msg="Connection retry failed. Check VPN / network connection and click Resume.")
                        return self.fetch_url(url, page_type=page_type)

                    return None
                time.sleep(backoff)

        return None

    def _can_connect(self, url: str) -> bool:
        """Check if network connectivity or target host is reachable."""
        if self.use_brave and self.brave_bridge:
            try:
                from urllib.parse import urlparse
                domain = urlparse(url).netloc
                test_url = f"https://{domain}/" if domain else url
                return self.brave_bridge.test_connectivity(test_url, timeout_sec=5.0)
            except Exception:
                return False
        try:
            import socket
            from urllib.parse import urlparse
            host = urlparse(url).netloc.split(":")[0]
            with socket.create_connection((host or "1.1.1.1", 443 if url.startswith("https") else 80), timeout=3.0):
                return True
        except Exception:
            return False

    def run_full_crawl(
        self,
        start_url: str,
        mode: str = "all",
        max_pages: Optional[int] = None,
        update_existing: bool = False,
        start_page: int = 1,
    ) -> None:
        """Run crawl in requested mode: all, index, enrich, retry, update with page range support."""
        self.start_url = start_url
        self.start_page = start_page
        self.max_pages = max_pages
        session_factory = get_session_factory()
        domain = urlparse(start_url).netloc

        # If start_page > 1, compute listing URL for that initial page
        initial_listing_url = start_url
        if start_page > 1:
            initial_listing_url = build_page_offset_url(start_url, page_number=start_page)
            self.log(f"Page Range: Starting crawl at Page {start_page} ({initial_listing_url})")

        with session_factory() as session:
            repo = Repository(session)
            website = repo.get_or_create_website(domain=domain, base_url=start_url, profile_name=self.profile.name)
            website_id = website.id
            repo.update_job_status(self.job_id, status="RUNNING", stage="INDEX" if mode in ("all", "index") else "ENRICH")

        range_desc = f"Pages {start_page} to {start_page + max_pages - 1}" if max_pages else f"Page {start_page} to End"
        self.log(f"Starting crawl for {start_url} (Domain: {domain}, Mode: {mode}, Range: {range_desc})")
        self.save_checkpoint(stage="INDEX" if mode in ("all", "index") else "ENRICH", current_listing_url=initial_listing_url, mode=mode)

        # ================= STAGE A: INDEX =================
        newly_indexed_topic_ids: Optional[List[int]] = None
        if mode in ("all", "index"):
            newly_indexed_topic_ids = self._run_stage_a(
                website_id=website_id,
                start_url=initial_listing_url,
                start_page=start_page,
                max_pages=max_pages,
                mode=mode,
            )
            if self.is_cancelled:
                self._handle_cancel()
                return

        # ================= STAGE B: ENRICH =================
        if mode in ("all", "enrich", "retry", "update"):
            # If Stage A ran (mode == "all"), enrich the exact topics discovered during this crawl run
            stage_b_target_ids = newly_indexed_topic_ids if mode == "all" else None
            self._run_stage_b(
                website_id=website_id,
                domain=domain,
                update_existing=update_existing,
                mode=mode,
                target_topic_ids=stage_b_target_ids,
            )
            if self.is_cancelled:
                self._handle_cancel()
                return

        self._finalize_job()

    def _run_stage_a(
        self,
        website_id: int,
        start_url: str,
        start_page: int = 1,
        max_pages: Optional[int] = None,
        mode: str = "all",
    ) -> List[int]:
        """Execute Stage A: Discover and index topics from listing pages within page range."""
        session_factory = get_session_factory()
        self.emit_progress("RUNNING", "INDEX", current_url=start_url, msg=f"Starting Stage A: Indexing listing pages (Starting at Page {start_page})...")

        current_listing_url: Optional[str] = start_url
        current_page_num = start_page
        indexed_ids: List[int] = []

        while current_listing_url and self.pagination_tracker.should_visit(current_listing_url):
            if self.is_cancelled:
                return indexed_ids
            while self.is_paused:
                time.sleep(0.5)
                if self.is_cancelled:
                    return indexed_ids

            self.pagination_tracker.mark_visited(current_listing_url)
            self.pages_discovered += 1
            self.pages_processed += 1
            self.log(f"Fetching listing page {current_page_num} ({self.pages_processed} in batch): {current_listing_url}")
            self.emit_progress("RUNNING", "INDEX", current_url=current_listing_url, msg=f"Indexing page {current_page_num}...")

            selector = self.fetch_url(current_listing_url, page_type="listing")
            if not selector:
                self.errors_count += 1
                with session_factory() as session:
                    repo = Repository(session)
                    repo.log_error(self.job_id, current_listing_url, "INDEX", "FetchError", f"Failed to fetch listing page {current_page_num}")
                self.save_checkpoint(stage="INDEX", current_listing_url=current_listing_url, mode=mode)
                break

            page_topics, next_page_url = self.adapter.extract_listing(selector, current_listing_url)

            # Anomaly check: if 0 topics found on the very first page of the batch
            if not page_topics:
                if self.pages_processed == 1:
                    msg = f"Extraction anomaly detected: 0 topics extracted on page {current_page_num} ({current_listing_url}). Stopping to protect database."
                    self.log(msg)
                    with session_factory() as session:
                        repo = Repository(session)
                        repo.log_error(self.job_id, current_listing_url, "INDEX", "AnomalyError", msg)
                        repo.update_job_status(self.job_id, status="FAILED", stage="INDEX")
                    self.emit_progress("FAILED", "INDEX", msg=msg)
                    self.errors_count += 1
                    self.save_checkpoint(stage="INDEX", current_listing_url=current_listing_url, mode=mode)
                    return indexed_ids
                else:
                    self.pages_processed -= 1
                    self.pages_discovered -= 1
                    self.log(f"No more topics found on page {current_page_num} ({current_listing_url}). Reached end of forum listings.")
                    break

            self.log(f"Found {len(page_topics)} topics on page {current_page_num}")

            # Try to extract the forum/section title from listing page
            forum_title = None
            for sel_q in ("h1.maintitle a", "h1.maintitle", "#nav-links a:last-child", "a.nav:last-child", "title"):
                try:
                    elems = selector.css(sel_q)
                    if elems:
                        txt = elems[0].text if hasattr(elems[0], "text") else elems[0].get_all_text()
                        if txt and len(txt.strip()) > 1:
                            forum_title = txt.strip()
                            break
                except Exception:
                    pass

            if not forum_title:
                import re
                m = re.search(r"[?&]f=(\d+)", current_listing_url)
                if m:
                    forum_title = f"Forum Section {m.group(1)}"

            with session_factory() as session:
                repo = Repository(session)
                for t in page_topics:
                    saved_topic = repo.upsert_topic(
                        website_id=website_id,
                        canonical_url=t["canonical_url"],
                        title=t["title"],
                        url=t["url"],
                        external_id=t.get("external_id"),
                        category=t.get("category") or forum_title,
                        torrent_size_text=t.get("torrent_size_text"),
                        torrent_size_bytes=t.get("torrent_size_bytes"),
                        video_quality=t.get("video_quality"),
                        status="INDEXED",
                    )
                    if saved_topic and saved_topic.id:
                        indexed_ids.append(saved_topic.id)

                repo.update_job_progress(
                    self.job_id,
                    pages_discovered=self.pages_discovered,
                    pages_processed=self.pages_processed,
                    topics_discovered=self.topics_discovered + len(page_topics),
                )

            self.topics_discovered += len(page_topics)
            self.save_checkpoint(stage="INDEX", current_listing_url=next_page_url, mode=mode)

            # Check if we reached the requested number of pages
            if max_pages is not None and self.pages_processed >= max_pages:
                end_page = start_page + max_pages - 1
                self.log(f"Reached page range limit ({self.pages_processed} pages crawled, finished Page {end_page}).")
                break

            current_page_num += 1
            # Fallback if next_page_url is missing but we haven't reached max_pages
            if not next_page_url and (max_pages is None or self.pages_processed < max_pages):
                next_page_url = build_page_offset_url(self.start_url, page_number=current_page_num)

            current_listing_url = next_page_url

        self.log(f"Stage A Index complete: Discovered {self.topics_discovered} topics across {self.pages_processed} pages (Pages {start_page} to {current_page_num - 1 if self.pages_processed > 0 else start_page}).")
        return indexed_ids

    def _run_stage_b(
        self,
        website_id: int,
        domain: str,
        update_existing: bool,
        mode: str,
        target_topic_ids: Optional[List[int]] = None,
    ) -> None:
        """Execute Stage B: Enrich topic details and download images."""
        session_factory = get_session_factory()
        self.emit_progress("RUNNING", "ENRICH", msg="Starting Stage B: Enriching topic details & downloading images...")
        with session_factory() as session:
            repo = Repository(session)
            repo.update_job_status(self.job_id, status="RUNNING", stage="ENRICH")

        filter_status: Optional[Any] = "INDEXED"
        if mode == "update" or update_existing:
            filter_status = None
        elif mode == "retry":
            filter_status = ["FAILED", "INDEXED"]

        with session_factory() as session:
            repo = Repository(session)
            if target_topic_ids is not None:
                from app.database.models import Topic
                topics_to_enrich = (
                    session.query(Topic)
                    .filter(Topic.id.in_(target_topic_ids))
                    .all()
                ) if target_topic_ids else []
            else:
                topics_to_enrich, _ = repo.query_topics(
                    website_id=website_id,
                    status=filter_status,
                    limit=50000,
                )

        total_to_enrich = len(topics_to_enrich)
        self.log(f"Stage B: Found {total_to_enrich} topics to enrich (mode: {mode}).")

        for index, topic in enumerate(topics_to_enrich, start=1):
            if self.is_cancelled:
                return
            while self.is_paused:
                time.sleep(0.5)
                if self.is_cancelled:
                    return

            # Skip topics already processed in this stage when resuming, unless explicitly in retry mode
            if topic.id in self.processed_topic_ids and mode != "retry":
                continue

            topic_url = topic.url
            self.log(f"Enriching topic ({index}/{total_to_enrich}): {topic.title} [{topic_url}]")
            self.emit_progress(
                "RUNNING",
                "ENRICH",
                current_url=topic_url,
                msg=f"Enriching topic {index}/{total_to_enrich}: {topic.title[:40]}...",
            )

            topic_selector = self.fetch_url(topic_url, page_type="topic")
            if not topic_selector:
                self.errors_count += 1
                with session_factory() as session:
                    repo = Repository(session)
                    repo.mark_topic_failed(topic.id, error_message="Failed to load topic page")
                    repo.log_error(self.job_id, topic_url, "ENRICH", "FetchError", "Failed to load topic page")
                self.processed_topic_ids.add(topic.id)
                self.last_processed_topic_id = topic.id
                continue

            try:
                topic_data = self.adapter.extract_topic(topic_selector, topic_url)
                snapshot_path = None
                if self.profile.options.save_html_snapshot:
                    snapshot_path = self.snapshot_service.save_snapshot(
                        site_domain=domain,
                        topic_id=topic.external_id or str(topic.id),
                        html_content=topic_selector.html_content if hasattr(topic_selector, "html_content") else topic_selector.body,
                    )

                with session_factory() as session:
                    repo = Repository(session)
                    updated_topic = repo.upsert_topic(
                        website_id=website_id,
                        canonical_url=topic.canonical_url,
                        title=topic_data.get("title") or topic.title,
                        url=topic_url,
                        external_id=topic_data.get("external_id") or topic.external_id,
                        category=topic_data.get("category"),
                        author=topic_data.get("author"),
                        torrent_size_text=topic_data.get("torrent_size_text") or topic.torrent_size_text,
                        torrent_size_bytes=topic_data.get("torrent_size_bytes") or topic.torrent_size_bytes,
                        content_text=topic_data.get("content_text"),
                        video_quality=topic_data.get("video_quality") or topic.video_quality,
                        video_specs=topic_data.get("video_specs") or topic.video_specs,
                        cover_image_url=topic_data.get("cover_image_url") or topic.cover_image_url,
                        status="ENRICHED",
                        created_at_site=topic_data.get("created_at_site"),
                    )
                    if snapshot_path:
                        updated_topic.snapshot_path = snapshot_path
                        session.commit()

                    image_urls = topic_data.get("image_urls") or []
                    cover_url = topic_data.get("cover_image_url") or topic.cover_image_url
                    if cover_url:
                        if cover_url in image_urls:
                            image_urls.remove(cover_url)
                        image_urls.insert(0, cover_url)

                    max_images = getattr(self.profile.options, "max_images_per_topic", None)
                    if max_images and max_images > 0:
                        image_urls = image_urls[:max_images]

                    if self.profile.options.download_images and image_urls:
                        if self.use_brave:
                            max_workers = 1
                        else:
                            max_concurrency = getattr(self.profile.options, "max_concurrency", 3) or 3
                            max_workers = max(1, min(max_concurrency, 5))

                        def _download_img_worker(item: Tuple[int, str]):
                            idx, img_url = item
                            img_bytes = None
                            if self.use_brave and self.brave_bridge:
                                img_bytes = self.brave_bridge.fetch_bytes(img_url, referer=f"https://{domain}/")
                            return self.image_storage.download_image(
                                source_url=img_url,
                                site_domain=domain,
                                topic_id=topic.external_id or str(topic.id),
                                index=idx,
                                cookies=self.cookies,
                                proxy=self.proxy,
                                image_bytes=img_bytes,
                            )

                        if self.use_brave:
                            img_results = [_download_img_worker(item) for item in enumerate(image_urls, start=1)]
                        else:
                            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                                img_results = list(executor.map(_download_img_worker, enumerate(image_urls, start=1)))

                        for img_meta in img_results:
                            if img_meta:
                                repo.upsert_image(
                                    topic_id=updated_topic.id,
                                    source_url=img_meta["source_url"],
                                    local_path=img_meta["local_path"],
                                    thumbnail_path=img_meta["thumbnail_path"],
                                    filename=img_meta["filename"],
                                    mime_type=img_meta["mime_type"],
                                    width=img_meta["width"],
                                    height=img_meta["height"],
                                    file_size=img_meta["file_size"],
                                    sha256=img_meta["sha256"],
                                    download_status="DOWNLOADED",
                                )
                                self.images_downloaded += 1

                    self.topics_processed += 1
                    self.processed_topic_ids.add(topic.id)
                    self.last_processed_topic_id = topic.id
                    repo.update_job_progress(
                        self.job_id,
                        topics_processed=self.topics_processed,
                        images_downloaded=self.images_downloaded,
                        errors_count=self.errors_count,
                    )

            except Exception as e:
                self.errors_count += 1
                self.log(f"Error enriching topic {topic_url}: {e}")
                with session_factory() as session:
                    repo = Repository(session)
                    repo.mark_topic_failed(topic.id, error_message=str(e))
                    repo.log_error(self.job_id, topic_url, "ENRICH", type(e).__name__, str(e))
                self.processed_topic_ids.add(topic.id)
                self.last_processed_topic_id = topic.id

            if index % 5 == 0 or index == total_to_enrich:
                self.save_checkpoint(stage="ENRICH", mode=mode)

    def resume(self, checkpoint_data: Optional[Dict[str, Any]] = None) -> None:
        """Resume a crawl job from a saved checkpoint."""
        if not checkpoint_data:
            checkpoint_data = self.load_checkpoint()

        if not checkpoint_data:
            msg = f"Cannot resume job {self.job_id}: no checkpoint data found."
            self.log(msg)
            self.emit_progress("FAILED", "FAILED", msg=msg)
            return

        self.start_url = checkpoint_data.get("start_url") or ""
        self.start_page = checkpoint_data.get("start_page", 1)
        self.max_pages = checkpoint_data.get("max_pages")
        self.pages_discovered = checkpoint_data.get("pages_discovered", 0)
        self.pages_processed = checkpoint_data.get("pages_processed", 0)
        self.topics_discovered = checkpoint_data.get("topics_discovered", 0)
        self.topics_processed = checkpoint_data.get("topics_processed", 0)
        self.images_downloaded = checkpoint_data.get("images_downloaded", 0)
        self.errors_count = checkpoint_data.get("errors_count", 0)
        self.last_processed_topic_id = checkpoint_data.get("last_processed_topic_id")
        self.processed_topic_ids = set(checkpoint_data.get("processed_topic_ids", []))

        for v in checkpoint_data.get("visited_urls", []):
            self.pagination_tracker.mark_visited(v)

        stage = checkpoint_data.get("stage", "INDEX")
        mode = checkpoint_data.get("mode", "all")
        current_listing_url = checkpoint_data.get("current_listing_url")

        self.log(f"Resuming job {self.job_id} at stage {stage} (Mode: {mode}, Visited {len(self.pagination_tracker.visited_urls)} pages)")

        session_factory = get_session_factory()
        domain = urlparse(self.start_url).netloc
        with session_factory() as session:
            repo = Repository(session)
            website = repo.get_or_create_website(domain=domain, base_url=self.start_url, profile_name=self.profile.name)
            website_id = website.id
            repo.update_job_status(self.job_id, status="RUNNING", stage=stage)

        if stage == "INDEX" and mode in ("all", "index"):
            target_url = current_listing_url or self.start_url
            self._run_stage_a(
                website_id=website_id,
                start_url=target_url,
                start_page=self.start_page,
                max_pages=self.max_pages,
                mode=mode,
            )
            if self.is_cancelled:
                self._handle_cancel()
                return

        if mode in ("all", "enrich", "retry", "update"):
            self._run_stage_b(website_id=website_id, domain=domain, update_existing=False, mode=mode)
            if self.is_cancelled:
                self._handle_cancel()
                return

        self._finalize_job()

    def _finalize_job(self) -> None:
        """Determine final status (COMPLETED, PARTIAL, or FAILED) and record completion."""
        session_factory = get_session_factory()
        if self.errors_count > 0:
            if self.topics_processed == 0 and self.topics_discovered == 0:
                final_status = "FAILED"
            else:
                final_status = "PARTIAL"
        else:
            final_status = "COMPLETED"

        with session_factory() as session:
            repo = Repository(session)
            repo.update_job_status(self.job_id, status=final_status, stage=final_status)

        final_msg = f"Crawl finished ({final_status})! Indexed: {self.topics_discovered}, Enriched: {self.topics_processed}, Images: {self.images_downloaded}, Errors: {self.errors_count}"
        self.log(final_msg)
        self.emit_progress(final_status, final_status, msg=final_msg)
        self.close()

    def _handle_cancel(self) -> None:
        self.log(f"Crawl job {self.job_id} cancelled by user.")
        session_factory = get_session_factory()
        with session_factory() as session:
            repo = Repository(session)
            repo.update_job_status(self.job_id, status="CANCELLED")
        self.emit_progress("CANCELLED", "CANCELLED", msg="Crawl cancelled.")
        self.close()

    def close(self) -> None:
        """Clean up background browser resources."""
        if self.brave_bridge:
            try:
                self.brave_bridge.close()
            except Exception:
                pass
            self.brave_bridge = None

    def test_listing_sample(self, listing_url: str) -> Dict[str, Any]:
        """Dry-run test of a single listing page without persisting."""
        try:
            self.log(f"Running listing extraction test on {listing_url}")
            selector = self.fetch_url(listing_url)
            if not selector:
                return {"error": "Failed to fetch page"}

            topics, next_page = self.adapter.extract_listing(selector, listing_url)
            return {
                "topics_count": len(topics),
                "sample_topics": topics[:5],
                "next_page_url": next_page,
            }
        finally:
            self.close()

    def test_first_topics(self, listing_url: str, count: int = 5) -> Dict[str, Any]:
        """Dry-run test of listing extraction AND full enrichment of first N topics."""
        try:
            self.log(f"Running full test of first {count} topics from {listing_url}")
            selector = self.fetch_url(listing_url)
            if not selector:
                return {"error": "Failed to fetch listing page"}

            topics, next_page = self.adapter.extract_listing(selector, listing_url)
            if not topics:
                return {"error": "No topics found on listing page", "topics_count": 0}

            sample_enriched = []
            for t in topics[:count]:
                t_url = t.get("url")
                self.log(f"Testing topic enrichment: {t_url}")
                t_sel = self.fetch_url(t_url)
                if t_sel:
                    details = self.adapter.extract_topic(t_sel, t_url)
                    sample_enriched.append({
                        "title": details.get("title") or t.get("title"),
                        "url": t_url,
                        "external_id": details.get("external_id") or t.get("external_id"),
                        "torrent_size_text": details.get("torrent_size_text") or t.get("torrent_size_text"),
                        "torrent_size_bytes": details.get("torrent_size_bytes") or t.get("torrent_size_bytes"),
                        "author": details.get("author"),
                        "category": details.get("category"),
                        "images_found": len(details.get("image_urls", [])),
                        "sample_image": details.get("image_urls", [None])[0] if details.get("image_urls") else None,
                    })
                else:
                    sample_enriched.append({
                        "title": t.get("title"),
                        "url": t_url,
                        "error": "Failed to fetch topic page",
                    })

            return {
                "topics_count": len(topics),
                "next_page_url": next_page,
                "tested_topics": sample_enriched,
            }
        finally:
            self.close()
