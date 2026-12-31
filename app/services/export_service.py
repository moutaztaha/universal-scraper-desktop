"""Data export service supporting CSV, JSON, and JSONL formats."""

from __future__ import annotations

import csv
import json
import logging
from pathlib import Path
from typing import List, Optional
from app.config import config
from app.database.database import get_session_factory
from app.database.repository import Repository
from app.database.models import Topic

logger = logging.getLogger(__name__)


class ExportService:
    """Exports topics and local archive metadata to various formats."""

    def __init__(self, exports_dir: Optional[Path] = None):
        self.exports_dir = exports_dir or config.exports_dir
        self.exports_dir.mkdir(parents=True, exist_ok=True)

    def export_topics(
        self,
        output_format: str = "csv",
        filename: Optional[str] = None,
        website_id: Optional[int] = None,
        min_size_bytes: Optional[int] = None,
        max_size_bytes: Optional[int] = None,
        query: Optional[str] = None,
    ) -> Path:
        """Export topics matching criteria to CSV, JSON, or JSONL."""
        session_factory = get_session_factory()
        with session_factory() as session:
            repo = Repository(session)
            topics, _ = repo.query_topics(
                website_id=website_id,
                query=query,
                min_size_bytes=min_size_bytes,
                max_size_bytes=max_size_bytes,
                limit=100000,
            )

            records = []
            for t in topics:
                records.append({
                    "id": t.id,
                    "title": t.title,
                    "url": t.url,
                    "canonical_url": t.canonical_url,
                    "external_id": t.external_id,
                    "torrent_size_text": t.torrent_size_text,
                    "torrent_size_bytes": t.torrent_size_bytes,
                    "video_quality": t.video_quality,
                    "video_specs": t.video_specs,
                    "resolution_width": getattr(t, "resolution_width", None),
                    "resolution_height": getattr(t, "resolution_height", None),
                    "cover_image_url": t.cover_image_url or (t.images[0].source_url if t.images else None),
                    "local_cover_image": t.images[0].local_path if (t.images and t.images[0].local_path) else None,
                    "author": t.author,
                    "category": t.category,
                    "created_at_site": t.created_at_site.isoformat() if t.created_at_site else None,
                    "image_count": len(t.images),
                    "status": t.status,
                    "scraped_at": t.scraped_at.isoformat() if t.scraped_at else None,
                })

        fmt = output_format.lower()
        if not filename:
            filename = f"export_{int(config.request_timeout)}_{fmt}.{fmt}"

        target_file = self.exports_dir / filename

        if fmt == "csv":
            with open(target_file, "w", newline="", encoding="utf-8-sig") as f:
                if records:
                    writer = csv.DictWriter(f, fieldnames=list(records[0].keys()))
                    writer.writeheader()
                    writer.writerows(records)
                else:
                    writer = csv.writer(f)
                    writer.writerow(["No matching records"])

        elif fmt == "json":
            with open(target_file, "w", encoding="utf-8") as f:
                json.dump(records, f, indent=2, ensure_ascii=False)

        elif fmt == "jsonl":
            with open(target_file, "w", encoding="utf-8") as f:
                for r in records:
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")

        logger.info("Exported %d records to %s", len(records), target_file)
        return target_file
