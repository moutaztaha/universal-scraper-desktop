"""Tests for Brave Browser CDP Bridge."""
from unittest.mock import MagicMock, patch
from pathlib import Path
from app.crawler.brave_bridge import BraveBridge


def test_find_brave_executable():
    """Verify finder returns a supported Chromium-based Path or None without crashing."""
    exe = BraveBridge.find_brave_executable()
    if exe is not None:
        assert isinstance(exe, Path)
        assert exe.name.lower() in {"brave.exe", "chrome.exe", "msedge.exe", "chromium.exe"}


def test_is_port_listening_closed_port():
    """Verify is_port_listening returns False on unreachable port."""
    assert BraveBridge.is_port_listening("http://127.0.0.1:59999", timeout=0.1) is False


def test_brave_bridge_fetch_response_mocked():
    """Verify fetch_response wraps content into a Scrapling Response."""
    bridge = BraveBridge()
    mock_page = MagicMock()
    mock_page.is_closed.return_value = False
    mock_page.content.return_value = "<html><body><h1>Brave Test</h1></body></html>"
    bridge._page = mock_page
    bridge._browser = MagicMock()
    bridge._browser.is_connected.return_value = True

    res = bridge.fetch_response("https://example.com")
    assert res.status == 200
    assert res.css("h1::text").extract_first() == "Brave Test"


def test_brave_bridge_fetch_bytes_mocked():
    """Verify fetch_bytes retrieves binary response."""
    bridge = BraveBridge()
    mock_context = MagicMock()
    valid_png = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"
        b"\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0\x00\x00\x03\x01\x01\x00\xc9\xfe\x92\xef\x00\x00\x00\x00IEND\xaeB`\x82"
    )
    mock_resp = MagicMock()
    mock_resp.status = 200
    mock_resp.body.return_value = valid_png
    mock_context.request.get.return_value = mock_resp
    bridge._context = mock_context
    bridge._browser = MagicMock()
    bridge._browser.is_connected.return_value = True

    data = bridge.fetch_bytes("https://example.com/logo.png")
    assert data == valid_png
