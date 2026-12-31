"""Unit tests for video resolution parsing and tier classification."""

import pytest
from app.extractors.resolution import parse_resolution, get_resolution_tier


def test_parse_resolution_dimensions():
    # 1080p explicit dimensions
    label, w, h = parse_resolution("AVC, 1920x1080, 23.976 fps")
    assert label == "1080p"
    assert w == 1920
    assert h == 1080

    # 720p with space
    label, w, h = parse_resolution("Video: 1280 x 720 @ 30fps")
    assert label == "720p"
    assert w == 1280
    assert h == 720

    # 480p standard
    label, w, h = parse_resolution("Xvid 640x480 25fps")
    assert label == "480p"
    assert w == 640
    assert h == 480

    # 576p standard
    label, w, h = parse_resolution("MPEG2 720x576 (4:3)")
    assert label == "576p"
    assert w == 720
    assert h == 576


def test_parse_resolution_pixel_wording():
    label, w, h = parse_resolution("AVC, 2 048 Kbps, 640 pixels, 480 pixels, 29.970 fps")
    assert label == "480p"
    assert w == 640
    assert h == 480


def test_parse_resolution_shorthand_tags():
    label, w, h = parse_resolution("Some Title [1080p] BDRip")
    assert label == "1080p"
    assert h == 1080

    label, w, h = parse_resolution("Movie 720p WEB-DL")
    assert label == "720p"
    assert h == 720

    label, w, h = parse_resolution("4K Ultra HD Remux")
    assert label == "4K (2160p)"
    assert w == 3840
    assert h == 2160


def test_parse_resolution_multi_source():
    # video_specs is empty, but title has resolution
    label, w, h = parse_resolution(None, "DVDRip", "Great Movie [1920x1080]")
    assert label == "1080p"
    assert w == 1920
    assert h == 1080

    # None sources
    label, w, h = parse_resolution(None, None, "")
    assert label is None
    assert w is None
    assert h is None


def test_get_resolution_tier():
    assert get_resolution_tier(2160) == "HD+ (720p+)"
    assert get_resolution_tier(1080) == "HD+ (720p+)"
    assert get_resolution_tier(720) == "HD+ (720p+)"
    assert get_resolution_tier(576) == "576p - 540p"
    assert get_resolution_tier(540) == "576p - 540p"
    assert get_resolution_tier(480) == "480p"
    assert get_resolution_tier(432) == "480p"
    assert get_resolution_tier(360) == "Low (<400p)"
    assert get_resolution_tier(None) == "Unknown"
