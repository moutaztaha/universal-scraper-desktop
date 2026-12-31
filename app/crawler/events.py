"""Event dataclasses and callbacks for real-time progress and UI decoupling."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Callable, Any


@dataclass
class CrawlProgressEvent:
    job_id: int
    status: str
    stage: str
    pages_discovered: int = 0
    pages_processed: int = 0
    topics_discovered: int = 0
    topics_processed: int = 0
    images_downloaded: int = 0
    errors_count: int = 0
    current_url: Optional[str] = None
    message: Optional[str] = None


# Type alias for event listeners
ProgressCallback = Callable[[CrawlProgressEvent], None]
LogCallback = Callable[[str], None]
