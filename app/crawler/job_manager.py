"""Job management, thread coordination, and background crawler lifecycles."""

from __future__ import annotations

import logging
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse
from app.config import config
from app.database.database import get_session_factory
from app.database.models import CrawlJob
from app.database.repository import Repository
from app.crawler.engine import CrawlerEngine
from app.crawler.events import ProgressCallback, LogCallback
from app.adapters.registry import AdapterRegistry
from app.adapters.generic import GenericProfileAdapter
from app.profiles.schema import SiteProfile
from app.profiles.loader import ProfileLoader
from app.credentials.manager import CredentialManager

logger = logging.getLogger("crawler")


class JobManager:
    """Coordinates running crawl jobs in background threads with durable resume support."""

    def __init__(self):
        self._active_engines: Dict[int, CrawlerEngine] = {}
        self._active_threads: Dict[int, threading.Thread] = {}
        self._lock = threading.Lock()

    def start_crawl(
        self,
        start_url: str,
        profile: SiteProfile,
        proxy: Optional[str] = None,
        username: Optional[str] = None,
        password: Optional[str] = None,
        progress_cb: Optional[ProgressCallback] = None,
        log_cb: Optional[LogCallback] = None,
        max_pages: Optional[int] = None,
        update_existing: bool = False,
        mode: str = "all",
        use_brave: bool = False,
        start_page: int = 1,
    ) -> int:
        """Create and launch a background crawl job."""
        domain = urlparse(start_url).netloc
        session_factory = get_session_factory()
        with session_factory() as session:
            repo = Repository(session)
            website = repo.get_or_create_website(domain=domain, base_url=start_url, profile_name=profile.name)
            job = repo.create_job(website_id=website.id, start_url=start_url)
            job_id = job.id

        # Check credentials & authenticate if required
        cookies = {}
        adapter = GenericProfileAdapter(profile)
        if profile.authentication.required:
            user, pwd = username, password
            if not user or not pwd:
                user, pwd = CredentialManager.get_credential(domain, username)
            if user and pwd:
                cookies = adapter.perform_login(user, pwd)

        engine = CrawlerEngine(
            adapter=adapter,
            profile=profile,
            job_id=job_id,
            progress_cb=progress_cb,
            log_cb=log_cb,
            proxy=proxy or config.http_proxy,
            cookies=cookies,
            use_brave=use_brave,
        )

        with self._lock:
            self._active_engines[job_id] = engine

        def worker():
            try:
                engine.run_full_crawl(
                    start_url=start_url,
                    mode=mode,
                    max_pages=max_pages,
                    update_existing=update_existing,
                    start_page=start_page,
                )
            finally:
                with self._lock:
                    self._active_engines.pop(job_id, None)
                    self._active_threads.pop(job_id, None)

        thread = threading.Thread(target=worker, daemon=True, name=f"CrawlWorker-{job_id}")
        with self._lock:
            self._active_threads[job_id] = thread
        thread.start()

        return job_id

    def pause_job(self, job_id: int) -> bool:
        with self._lock:
            engine = self._active_engines.get(job_id)
            if engine:
                engine.is_paused = True
                engine.emit_progress("PAUSED", "PAUSED", msg="Job paused.")
                session_factory = get_session_factory()
                with session_factory() as session:
                    repo = Repository(session)
                    repo.update_job_status(job_id, status="PAUSED")
                return True
        return False

    def resume_job(
        self,
        job_id: int,
        proxy: Optional[str] = None,
        progress_cb: Optional[ProgressCallback] = None,
        log_cb: Optional[LogCallback] = None,
        use_brave: bool = False,
    ) -> bool:
        """Resume paused in-memory job or restore from durable disk checkpoint."""
        with self._lock:
            engine = self._active_engines.get(job_id)
            thread = self._active_threads.get(job_id)
            if engine and thread and thread.is_alive():
                engine.is_paused = False
                engine.emit_progress("RUNNING", "RUNNING", msg="Job resumed.")
                session_factory = get_session_factory()
                with session_factory() as session:
                    repo = Repository(session)
                    repo.update_job_status(job_id, status="RUNNING")
                return True
            else:
                self._active_engines.pop(job_id, None)
                self._active_threads.pop(job_id, None)

        return self.resume_job_from_disk(
            job_id,
            proxy=proxy,
            progress_cb=progress_cb,
            log_cb=log_cb,
            use_brave=use_brave,
        )

    def resume_job_from_disk(
        self,
        job_id: int,
        proxy: Optional[str] = None,
        progress_cb: Optional[ProgressCallback] = None,
        log_cb: Optional[LogCallback] = None,
        use_brave: bool = False,
    ) -> bool:
        """Durable resume: Load checkpoint from disk/DB, reconstruct engine, and restart crawl."""
        with self._lock:
            thread = self._active_threads.get(job_id)
            if thread and thread.is_alive():
                logger.warning("Job %d is already active in memory.", job_id)
                return False
            self._active_engines.pop(job_id, None)
            self._active_threads.pop(job_id, None)

        session_factory = get_session_factory()
        with session_factory() as session:
            repo = Repository(session)
            job = repo.get_job(job_id)
            if not job:
                logger.error("Job %d not found in database.", job_id)
                return False
            website = job.website
            profile_name = website.profile_name if website else "Generic"
            domain = website.domain if website else urlparse(job.start_url).netloc
            start_url = job.start_url

        loader = ProfileLoader()
        profile = loader.get_profile(profile_name) or loader.get_profile("Generic")
        if not profile:
            logger.error("Could not find profile '%s' for job %d.", profile_name, job_id)
            return False

        cookies = {}
        adapter = GenericProfileAdapter(profile)
        if profile.authentication.required:
            user, pwd = CredentialManager.get_credential(domain)
            if user and pwd:
                cookies = adapter.perform_login(user, pwd)

        engine = CrawlerEngine(
            adapter=adapter,
            profile=profile,
            job_id=job_id,
            progress_cb=progress_cb,
            log_cb=log_cb,
            proxy=proxy or config.http_proxy,
            cookies=cookies,
            use_brave=use_brave,
        )

        chk_data = engine.load_checkpoint()
        if not chk_data:
            logger.error("No checkpoint found on disk or in DB for job %d.", job_id)
            return False

        with self._lock:
            self._active_engines[job_id] = engine

        def worker():
            try:
                engine.resume(chk_data)
            finally:
                with self._lock:
                    self._active_engines.pop(job_id, None)
                    self._active_threads.pop(job_id, None)

        thread = threading.Thread(target=worker, daemon=True, name=f"ResumeWorker-{job_id}")
        with self._lock:
            self._active_threads[job_id] = thread
        thread.start()

        return True

    def detect_incomplete_jobs(self) -> List[Dict[str, Any]]:
        """Identify unfinished jobs (RUNNING, PAUSED, PARTIAL, FAILED) that can be resumed."""
        session_factory = get_session_factory()
        results = []
        with session_factory() as session:
            jobs = (
                session.query(CrawlJob)
                .filter(CrawlJob.status.in_(["RUNNING", "PAUSED", "PARTIAL", "FAILED"]))
                .order_by(CrawlJob.id.desc())
                .all()
            )
            for j in jobs:
                chk_path = Path(j.checkpoint_location) if j.checkpoint_location else (config.crawl_state_dir / f"job_{j.id}.json")
                domain = j.website.domain if j.website else "unknown"
                results.append({
                    "job_id": j.id,
                    "website_id": j.website_id,
                    "domain": domain,
                    "start_url": j.start_url,
                    "status": j.status,
                    "stage": j.stage,
                    "pages_processed": j.pages_processed,
                    "topics_processed": j.topics_processed,
                    "errors_count": j.errors_count,
                    "has_checkpoint": chk_path.exists(),
                    "checkpoint_path": str(chk_path) if chk_path.exists() else None,
                    "updated_at": str(j.updated_at) if j.updated_at else str(j.created_at),
                })
        return results

    def cancel_job(self, job_id: int) -> bool:
        with self._lock:
            engine = self._active_engines.get(job_id)
            if engine:
                engine.is_cancelled = True
                return True
        return False

    def is_job_running(self, job_id: int) -> bool:
        with self._lock:
            return job_id in self._active_engines


# Global job manager singleton
job_manager = JobManager()
