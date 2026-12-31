"""Image downloading, validation, deduplication, and thumbnail generation."""

from __future__ import annotations

import hashlib
import logging
from io import BytesIO
from pathlib import Path
from typing import Optional, Dict, Any
from urllib.parse import urlparse
from PIL import Image as PILImage
from scrapling import Fetcher
from app.config import config
from app.storage.filesystem import sanitize_filename, ensure_directory

logger = logging.getLogger("crawler")


class ImageStorageService:
    """Handles downloading, caching, hashing, deduplicating, and thumbnailing images."""

    def __init__(self, images_dir: Optional[Path] = None, thumbnails_dir: Optional[Path] = None):
        self.images_dir = images_dir or config.images_dir
        self.thumbnails_dir = thumbnails_dir or config.thumbnails_dir
        self._hash_to_path: Dict[str, str] = {}
        self._hash_to_thumb: Dict[str, Optional[str]] = {}

    def get_topic_image_dir(self, site_domain: str, topic_id: str) -> Path:
        clean_site = sanitize_filename(site_domain)
        clean_topic = sanitize_filename(str(topic_id))
        return ensure_directory(self.images_dir / clean_site / clean_topic)

    def get_topic_thumbnail_dir(self, site_domain: str, topic_id: str) -> Path:
        clean_site = sanitize_filename(site_domain)
        clean_topic = sanitize_filename(str(topic_id))
        return ensure_directory(self.thumbnails_dir / clean_site / clean_topic)

    def download_image(
        self,
        source_url: str,
        site_domain: str,
        topic_id: str,
        index: int = 1,
        cookies: Optional[dict] = None,
        headers: Optional[dict] = None,
        proxy: Optional[str] = None,
        image_bytes: Optional[bytes] = None,
        custom_bytes: Optional[bytes] = None,
        **kwargs,
    ) -> Optional[Dict[str, Any]]:
        """Download an image, verify content, deduplicate by SHA-256, and generate thumbnail."""
        if not source_url or not source_url.startswith(("http://", "https://")):
            return None

        if image_bytes is None and custom_bytes is not None:
            image_bytes = custom_bytes

        # Build paths
        img_dir = self.get_topic_image_dir(site_domain, topic_id)
        thumb_dir = self.get_topic_thumbnail_dir(site_domain, topic_id)

        parsed_path = urlparse(source_url).path
        ext = Path(parsed_path).suffix.lower()
        if not ext or ext not in (".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"):
            ext = ".jpg"

        filename = f"{index:03d}{ext}"
        target_file = img_dir / filename
        thumb_file = thumb_dir / f"{index:03d}_thumb.webp"

        try:
            req_headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                "Referer": f"https://{site_domain}/" if site_domain else "https://example-forum.org/",
                "Sec-Fetch-Dest": "image",
                "Sec-Fetch-Mode": "no-cors",
                "Sec-Fetch-Site": "cross-site",
                "Accept": "image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8",
            }
            if headers:
                req_headers.update(headers)

            if image_bytes is not None:
                # Check if given bytes are actually a valid image (and not an HTML redirect page)
                try:
                    with PILImage.open(BytesIO(image_bytes)) as test_pil:
                        test_pil.verify()
                except Exception:
                    logger.debug("Provided image bytes for %s were invalid/HTML. Re-fetching directly...", source_url)
                    image_bytes = None

            if image_bytes is None:
                img_timeout = min(config.request_timeout, 8.0)
                # 1. First attempt: curl_cffi with chrome impersonation and image headers
                try:
                    import curl_cffi.requests as curl_requests
                    r = curl_requests.get(
                        source_url,
                        headers=req_headers,
                        impersonate="chrome120",
                        timeout=img_timeout,
                    )
                    if r.status_code == 200 and r.content and len(r.content) > 100:
                        image_bytes = r.content
                except Exception as curl_err:
                    logger.debug("curl_cffi download failed for %s: %s", source_url, curl_err)

            if image_bytes is None:
                img_timeout = min(config.request_timeout, 8.0)
                # 2. Second attempt: Scrapling Fetcher
                try:
                    response = Fetcher.get(
                        source_url,
                        cookies=cookies,
                        headers=req_headers,
                        proxy=proxy,
                        timeout=img_timeout,
                        retries=0,
                    )
                    if response and response.status == 200 and response.body:
                        image_bytes = response.body
                except Exception as fetch_err:
                    logger.debug("Fetcher download failed for %s: %s", source_url, fetch_err)

            if image_bytes is None:
                logger.warning("Failed to download image %s", source_url)
                return None

            sha256_hash = hashlib.sha256(image_bytes).hexdigest()
            file_size = len(image_bytes)

            # Check if identical content hash already downloaded (Deduplication)
            reused_path = None
            reused_thumb = None

            if sha256_hash in self._hash_to_path and Path(self._hash_to_path[sha256_hash]).exists():
                reused_path = self._hash_to_path[sha256_hash]
                reused_thumb = self._hash_to_thumb.get(sha256_hash)
            else:
                # Durable check in database across restarts and jobs
                try:
                    from app.database.database import get_session_factory
                    from app.database.repository import Repository
                    session_factory = get_session_factory()
                    with session_factory() as session:
                        repo = Repository(session)
                        db_img = repo.find_image_by_hash(sha256_hash)
                        if db_img and db_img.local_path and Path(db_img.local_path).exists():
                            reused_path = db_img.local_path
                            reused_thumb = db_img.thumbnail_path
                            self._hash_to_path[sha256_hash] = reused_path
                            self._hash_to_thumb[sha256_hash] = reused_thumb
                except Exception as db_dedup_err:
                    logger.debug("Database image dedup lookup skipped: %s", db_dedup_err)

            if reused_path:
                logger.info("Image %s matches existing SHA-256 (%s) — deduplicating.", source_url, sha256_hash[:8])
                with PILImage.open(reused_path) as pil_img:
                    width, height = pil_img.size
                    mime_type = PILImage.MIME.get(pil_img.format, f"image/{pil_img.format.lower()}" if pil_img.format else "image/jpeg")

                return {
                    "source_url": source_url,
                    "local_path": reused_path,
                    "thumbnail_path": reused_thumb,
                    "filename": Path(reused_path).name,
                    "mime_type": mime_type,
                    "width": width,
                    "height": height,
                    "file_size": file_size,
                    "sha256": sha256_hash,
                    "download_status": "DEDUPLICATED",
                }

            # Validate with Pillow
            with PILImage.open(BytesIO(image_bytes)) as pil_img:
                width, height = pil_img.size
                mime_type = PILImage.MIME.get(pil_img.format, f"image/{pil_img.format.lower()}" if pil_img.format else "image/jpeg")

                # Save original file
                with open(target_file, "wb") as f:
                    f.write(image_bytes)

                # Generate thumbnail if enabled
                if config.generate_thumbnails:
                    thumb_img = pil_img.copy()
                    thumb_img.thumbnail(config.thumbnail_size)
                    if thumb_img.mode in ("RGBA", "LA", "P", "CMYK"):
                        thumb_img = thumb_img.convert("RGB")
                    thumb_img.save(thumb_file, format="WEBP", quality=80)

            saved_thumb = str(thumb_file) if config.generate_thumbnails and thumb_file.exists() else None
            self._hash_to_path[sha256_hash] = str(target_file)
            self._hash_to_thumb[sha256_hash] = saved_thumb

            return {
                "source_url": source_url,
                "local_path": str(target_file),
                "thumbnail_path": str(thumb_file) if config.generate_thumbnails and thumb_file.exists() else None,
                "filename": filename,
                "mime_type": mime_type,
                "width": width,
                "height": height,
                "file_size": file_size,
                "sha256": sha256_hash,
                "download_status": "DOWNLOADED",
            }

        except Exception as e:
            logger.error("Error downloading image %s: %s", source_url, e)
            return None
