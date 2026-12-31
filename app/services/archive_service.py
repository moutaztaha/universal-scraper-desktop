"""Archive management, storage statistics, and backup services."""

from __future__ import annotations

import shutil
from datetime import datetime
from pathlib import Path
from typing import Dict, Any
from app.config import config
from app.extractors.sizes import format_bytes


class ArchiveService:
    """Provides storage statistics and backup operations."""

    def __init__(self, data_dir: Path | None = None):
        self.data_dir = data_dir or config.data_dir
        self._cached_stats: Dict[str, Any] | None = None
        self._cached_time: float = 0.0

    def get_storage_stats(self, force_refresh: bool = False) -> Dict[str, Any]:
        """Compute disk space usage across storage components with 60s in-memory caching."""
        import time
        now = time.time()
        if not force_refresh and self._cached_stats is not None and (now - self._cached_time < 60.0):
            return self._cached_stats

        def dir_size(p: Path) -> int:
            if not p.exists():
                return 0
            try:
                return sum(f.stat().st_size for f in p.rglob("*") if f.is_file())
            except Exception:
                return 0

        db_path = config.database_path
        db_size = db_path.stat().st_size if db_path.exists() else 0

        # Fast query for image bytes from DB instead of walking 10,000 files on disk
        img_size = 0
        try:
            from app.database.database import get_session_factory
            from sqlalchemy import text
            with get_session_factory()() as s:
                db_sum = s.execute(text("SELECT SUM(file_size) FROM images")).scalar()
                if db_sum is not None:
                    img_size = int(db_sum)
        except Exception:
            pass

        if img_size == 0:
            img_size = dir_size(config.images_dir)

        thumb_size = dir_size(config.thumbnails_dir)
        snap_size = dir_size(config.snapshots_dir)
        log_size = dir_size(config.logs_dir)
        export_size = dir_size(config.exports_dir)
        total_size = db_size + img_size + thumb_size + snap_size + log_size + export_size

        stats = {
            "database_bytes": db_size,
            "database_text": format_bytes(db_size),
            "images_bytes": img_size,
            "images_text": format_bytes(img_size),
            "thumbnails_bytes": thumb_size,
            "thumbnails_text": format_bytes(thumb_size),
            "snapshots_bytes": snap_size,
            "snapshots_text": format_bytes(snap_size),
            "logs_bytes": log_size,
            "logs_text": format_bytes(log_size),
            "exports_bytes": export_size,
            "exports_text": format_bytes(export_size),
            "total_bytes": total_size,
            "total_text": format_bytes(total_size),
        }
        self._cached_stats = stats
        self._cached_time = now
        return stats

    def backup_database(self, destination_dir: Path | None = None) -> Path:
        """Create a timestamped backup copy of SQLite database."""
        dest = destination_dir or (self.data_dir / "backups")
        dest.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        backup_file = dest / f"backup_universal_scraper_{timestamp}.db"
        shutil.copy2(config.database_path, backup_file)
        return backup_file
