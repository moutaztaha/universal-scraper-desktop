"""Base abstract class for website adapters."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, Tuple
from scrapling import Selector


class SiteAdapter(ABC):
    """Abstract interface for all site scraping adapters."""

    @abstractmethod
    def can_handle(self, url: str) -> bool:
        """Check if this adapter can handle the given URL."""
        pass

    @abstractmethod
    def extract_listing(self, selector: Selector, current_url: str) -> Tuple[List[Dict[str, Any]], Optional[str]]:
        """Extract topic items and next page link from a listing page.
        
        Returns:
            (list_of_topic_dicts, next_page_url_or_none)
        """
        pass

    @abstractmethod
    def extract_topic(self, selector: Selector, current_url: str) -> Dict[str, Any]:
        """Extract detailed metadata and image URLs from a topic page.
        
        Returns:
            Dict containing title, torrent_size_text, torrent_size_bytes,
            images, author, dates, category, etc.
        """
        pass

    def perform_login(self, username: Optional[str], password: Optional[str]) -> Dict[str, str]:
        """Perform site login if required and return session cookies. Default returns empty dict."""
        return {}
