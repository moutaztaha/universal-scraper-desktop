"""HTML snapshot storage with gzip compression."""

from __future__ import annotations

import gzip
import logging
from pathlib import Path
from typing import Optional
from app.config import config
from app.storage.filesystem import sanitize_filename, ensure_directory

logger = logging.getLogger(__name__)


class SnapshotService:
    """Saves raw HTML snapshots of scraped pages."""

    def __init__(self, snapshots_dir: Optional[Path] = None):
        self.snapshots_dir = snapshots_dir or config.snapshots_dir

    def save_snapshot(self, site_domain: str, topic_id: str, html_content: str | bytes) -> Optional[str]:
        if not html_content:
            return None

        clean_site = sanitize_filename(site_domain)
        clean_topic = sanitize_filename(str(topic_id))
        target_dir = ensure_directory(self.snapshots_dir / clean_site)
        target_file = target_dir / f"{clean_topic}.html.gz"

        try:
            if isinstance(html_content, str):
                data = html_content.encode("utf-8")
            else:
                data = html_content

            with gzip.open(target_file, "wb") as f:
                f.write(data)

            return str(target_file)
        except Exception as e:
            logger.error("Failed to save HTML snapshot for %s/%s: %s", site_domain, topic_id, e)
            return None

    def read_snapshot(self, snapshot_path: str) -> Optional[str]:
        path = Path(snapshot_path)
        if not path.exists():
            return None
        try:
            if path.suffix == ".gz":
                with gzip.open(path, "rt", encoding="utf-8", errors="replace") as f:
                    return f.read()
            else:
                with open(path, "r", encoding="utf-8", errors="replace") as f:
                    return f.read()
        except Exception as e:
            logger.error("Failed to read snapshot %s: %s", snapshot_path, e)
            return None
