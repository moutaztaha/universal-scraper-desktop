"""Acceptance tests for image content hashing and SHA-256 deduplication."""

from io import BytesIO
from PIL import Image as PILImage
from app.storage.images import ImageStorageService


def test_image_sha256_deduplication(tmp_path, monkeypatch):
    """Verify that identical images downloaded multiple times are deduplicated."""
    service = ImageStorageService(
        images_dir=tmp_path / "images",
        thumbnails_dir=tmp_path / "thumbnails",
    )

    # Create dummy 100x100 PNG
    img = PILImage.new("RGB", (100, 100), color=(255, 0, 0))
    buf = BytesIO()
    img.save(buf, format="PNG")
    raw_bytes = buf.getvalue()

    class MockResponse:
        status = 200
        body = raw_bytes

    from scrapling import Fetcher
    monkeypatch.setattr(Fetcher, "get", lambda *args, **kwargs: MockResponse())

    # 1. Download first time
    meta1 = service.download_image(
        source_url="https://example.com/cover1.png",
        site_domain="example.com",
        topic_id="101",
        index=1,
    )
    assert meta1 is not None
    assert meta1["download_status"] == "DOWNLOADED"
    assert meta1["sha256"] is not None

    # 2. Download second time with different URL but exact same image content
    meta2 = service.download_image(
        source_url="https://example.com/cover_duplicate.png",
        site_domain="example.com",
        topic_id="102",
        index=1,
    )
    assert meta2 is not None
    assert meta2["download_status"] == "DEDUPLICATED"
    assert meta2["sha256"] == meta1["sha256"]
    assert meta2["local_path"] == meta1["local_path"]
