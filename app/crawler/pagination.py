"""Pagination loop detection and visited URL tracker."""

from __future__ import annotations

import logging
from typing import Set, Optional
from app.extractors.links import canonicalize_url

logger = logging.getLogger("crawler")


class PaginationTracker:
    """Safely traverses pagination without infinite loops or revisiting pages."""

    def __init__(self, max_pages: Optional[int] = None):
        self.visited_urls: Set[str] = set()
        self.max_pages = max_pages or 100000

    def should_visit(self, url: Optional[str]) -> bool:
        if not url:
            return False
        if self.max_pages is not None and len(self.visited_urls) >= self.max_pages:
            logger.warning("Reached maximum page limit (%d)", self.max_pages)
            return False

        canonical = canonicalize_url(url)
        if not canonical:
            return False

        if canonical in self.visited_urls:
            logger.debug("Page already visited: %s", canonical)
            return False

        return True

    def mark_visited(self, url: str) -> None:
        canonical = canonicalize_url(url)
        if canonical:
            self.visited_urls.add(canonical)

    @property
    def pages_count(self) -> int:
        return len(self.visited_urls)
