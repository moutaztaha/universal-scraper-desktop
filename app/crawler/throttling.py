"""Polite request throttling, rate limiting, and exponential backoff."""

from __future__ import annotations

import random
import time
import logging
from typing import Optional

logger = logging.getLogger("crawler")


class Throttler:
    """Manages polite delay between consecutive requests with random jitter."""

    def __init__(self, base_delay: float = 1.0, jitter_pct: float = 0.2):
        import threading
        self.base_delay = max(0.0, base_delay)
        self.jitter_pct = jitter_pct
        self.last_request_time: float = 0.0
        self._lock = threading.Lock()

    def wait(self) -> None:
        """Sleep if needed to satisfy polite rate limiting with thread safety."""
        if self.base_delay <= 0:
            return

        with self._lock:
            now = time.time()
            elapsed = now - self.last_request_time
            jitter = random.uniform(-self.jitter_pct, self.jitter_pct) * self.base_delay
            required_delay = max(0.0, self.base_delay + jitter)

            if elapsed < required_delay:
                sleep_time = required_delay - elapsed
                time.sleep(sleep_time)

            self.last_request_time = time.time()

    @staticmethod
    def calculate_backoff(attempt: int, base_factor: float = 2.0, max_delay: float = 60.0) -> float:
        """Calculate exponential backoff with jitter for retries."""
        delay = min(max_delay, (base_factor ** attempt) + random.uniform(0.5, 1.5))
        return delay


class RobotsTxtManager:
    """Fetches and enforces robots.txt compliance per domain."""

    def __init__(self, user_agent: str = "UniversalScraper"):
        self.user_agent = user_agent
        self._parsers: dict[str, Any] = {}

    def can_fetch(self, url: str) -> bool:
        """Check if robots.txt allows crawling the given URL."""
        from urllib.parse import urlparse
        from urllib.robotparser import RobotFileParser
        from scrapling import Fetcher

        parsed = urlparse(url)
        domain = parsed.netloc.lower()
        if not domain:
            return True

        if domain not in self._parsers:
            robots_url = f"{parsed.scheme}://{domain}/robots.txt"
            rp = RobotFileParser()
            try:
                res = Fetcher.get(robots_url, timeout=10)
                if res.status == 200 and res.text:
                    rp.parse(res.text.splitlines())
                else:
                    rp.allow_all = True
            except Exception as e:
                logger.debug("Failed to retrieve robots.txt for %s: %s", domain, e)
                rp.allow_all = True

            self._parsers[domain] = rp

        parser = self._parsers[domain]
        return parser.can_fetch(self.user_agent, url)
