"""
Brave Browser CDP Bridge.
Enables routing scraping and media downloads through Brave Browser with active extensions (e.g. uVPN).
"""
from __future__ import annotations

import json
import logging
import os
import subprocess
import time
from pathlib import Path
from typing import Callable, Optional, Tuple
import urllib.request

logger = logging.getLogger(__name__)

DEFAULT_BRAVE_PATHS = [
    Path(os.environ.get("PROGRAMFILES", "C:\\Program Files")) / "BraveSoftware" / "Brave-Browser" / "Application" / "brave.exe",
    Path(os.environ.get("PROGRAMFILES(X86)", "C:\\Program Files (x86)")) / "BraveSoftware" / "Brave-Browser" / "Application" / "brave.exe",
    Path(os.environ.get("LOCALAPPDATA", "C:\\Users\\Default\\AppData\\Local")) / "BraveSoftware" / "Brave-Browser" / "Application" / "brave.exe",
    Path(os.environ.get("PROGRAMFILES", "C:\\Program Files")) / "Google" / "Chrome" / "Application" / "chrome.exe",
    Path(os.environ.get("PROGRAMFILES(X86)", "C:\\Program Files (x86)")) / "Google" / "Chrome" / "Application" / "chrome.exe",
    Path(os.environ.get("PROGRAMFILES(X86)", "C:\\Program Files (x86)")) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
]


import threading

class BraveBridge:
    """Manages connection to Brave via Chrome DevTools Protocol (CDP)."""

    def __init__(self, cdp_url: str = "http://127.0.0.1:9222"):
        self.cdp_url = cdp_url.rstrip("/")
        self._lock = threading.Lock()
        self._pw = None
        self._browser = None
        self._context = None
        self._page = None
        self._worker_target_id: Optional[str] = None
        self._asset_page = None

    @classmethod
    def find_brave_executable(cls) -> Optional[Path]:
        """Find the local Brave (or Chrome/Edge fallback) browser executable path."""
        for p in DEFAULT_BRAVE_PATHS:
            if p.is_file():
                return p
        return None

    @classmethod
    def is_port_listening(cls, cdp_url: str = "http://127.0.0.1:9222", timeout: float = 2.0) -> bool:
        """Check if Brave CDP endpoint is responding."""
        try:
            url = f"{cdp_url.rstrip('/')}/json/version"
            req = urllib.request.Request(url, headers={"User-Agent": "UniversalScraper"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return bool(data.get("webSocketDebuggerUrl"))
        except Exception:
            return False

    @classmethod
    def launch_brave(cls, port: int = 9222, use_dedicated_profile: bool = True) -> Tuple[bool, str]:
        """Launch browser with remote debugging port and remote-allow-origins enabled."""
        exe = cls.find_brave_executable()
        if not exe:
            return False, "No compatible browser (Brave, Chrome, Edge) found in installation directories."

        if cls.is_port_listening(f"http://127.0.0.1:{port}", timeout=1.0):
            return True, f"Browser bridge is already active and listening on port {port}."

        try:
            cmd = [
                str(exe),
                f"--remote-debugging-port={port}",
                "--remote-allow-origins=*",
                "--no-first-run",
                "--no-default-browser-check",
            ]
            if use_dedicated_profile:
                profile_dir = Path(os.environ.get("LOCALAPPDATA", "C:\\Users\\Default\\AppData\\Local")) / "UniversalScraper" / "BrowserProfile"
                profile_dir.mkdir(parents=True, exist_ok=True)
                cmd.append(f"--user-data-dir={profile_dir}")
            
            cmd.append("about:blank")

            creation_flags = 0
            if os.name == "nt":
                creation_flags = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
            subprocess.Popen(cmd, shell=False, creationflags=creation_flags)

            for _ in range(16):
                time.sleep(0.5)
                if cls.is_port_listening(f"http://127.0.0.1:{port}", timeout=1.0):
                    bname = "Brave" if "brave" in str(exe).lower() else ("Chrome" if "chrome" in str(exe).lower() else "Edge")
                    return True, f"{bname} launched with remote debugging on port {port}."

            return False, (
                f"Browser started, but port {port} is not responding.\n"
                "Please verify firewall settings or launch manually with --remote-debugging-port=9222."
            )
        except Exception as e:
            return False, f"Failed to launch browser: {e}"

    @classmethod
    def restart_brave(cls, port: int = 9222) -> Tuple[bool, str]:
        """Terminate existing Brave processes and restart with remote debugging enabled."""
        exe = cls.find_brave_executable()
        if not exe:
            return False, "Browser executable not found."

        if os.name == "nt":
            try:
                subprocess.run(["taskkill", "/IM", "brave.exe", "/F"], capture_output=True, timeout=5)
            except Exception:
                pass
        time.sleep(1.0)
        return cls.launch_brave(port=port, use_dedicated_profile=True)

    def connect(self) -> None:
        """Establish or verify connection to Brave CDP without opening blank tabs."""
        if self._browser and self._browser.is_connected() and self._context:
            return

        from playwright.sync_api import sync_playwright

        if not self._pw:
            self._pw = sync_playwright().start()

        if not self._browser or not self._browser.is_connected():
            self._browser = self._pw.chromium.connect_over_cdp(self.cdp_url)

        if not self._context:
            self._context = self._browser.contexts[0] if self._browser.contexts else self._browser.new_context()

    def _ensure_worker_page(self):
        """Ensure a single minimized background worker page exists, completely isolated from user's tabs."""
        if self._page is not None:
            try:
                if hasattr(self._page, "is_closed") and not self._page.is_closed():
                    return self._page
            except Exception:
                pass

        self.connect()
        try:
            existing_pages = set(self._context.pages) if self._context else set()
            cdp = self._browser.new_browser_cdp_session()
            target = cdp.send("Target.createTarget", {"url": "about:blank", "newWindow": True})
            self._worker_target_id = target.get("targetId")

            # Immediately minimize worker window so it never interrupts or steals focus from user
            if self._worker_target_id:
                try:
                    w = cdp.send("Browser.getWindowForTarget", {"targetId": self._worker_target_id})
                    wid = w.get("windowId")
                    if wid:
                        cdp.send("Browser.setWindowBounds", {"windowId": wid, "bounds": {"windowState": "minimized"}})
                except Exception as we:
                    logger.debug("Could not minimize worker window: %s", we)

            # Detect the new Playwright Page corresponding to this window
            worker = None
            if self._context:
                for _ in range(20):
                    new_pages = [p for p in self._context.pages if p not in existing_pages]
                    if new_pages:
                        worker = new_pages[0]
                        break
                    time.sleep(0.05)

                if not worker and self._context.pages:
                    worker = self._context.pages[-1]

            self._page = worker
            return self._page
        except Exception as e:
            logger.warning("Failed to create dedicated background worker page, falling back to context page: %s", e)
            if self._context:
                self._page = self._context.new_page()
            return self._page

    def _close_worker_page(self) -> None:
        """Close the dedicated worker page and its background window target."""
        try:
            if self._page and hasattr(self._page, "is_closed") and not self._page.is_closed():
                self._page.close()
        except Exception:
            pass
        self._page = None

        if self._worker_target_id and self._browser and self._browser.is_connected():
            try:
                cdp = self._browser.new_browser_cdp_session()
                cdp.send("Target.closeTarget", {"targetId": self._worker_target_id})
            except Exception:
                pass
        self._worker_target_id = None

    def fetch_response(
        self,
        url: str,
        timeout_sec: float = 25.0,
        challenge_callback: Optional[Callable[[str], None]] = None,
    ):
        """Navigate to URL via Brave CDP, auto-detect Cloudflare challenges, and return a Scrapling Response object."""
        from scrapling.engines.toolbelt.custom import Response

        with self._lock:
            page = self._ensure_worker_page()
            if not page:
                raise RuntimeError("Failed to obtain worker page for Brave CDP navigation.")

            def _check_and_wait_challenge(target_page) -> str:
                time.sleep(1.0)
                cur_title = (target_page.title() or "").lower()
                raw_html = target_page.content()
                is_challenge = any(
                    marker in cur_title or marker in raw_html.lower()
                    for marker in (
                        "just a moment",
                        "additional verification required",
                        "security check",
                        "attention required",
                        "cf-turnstile",
                    )
                )

                if is_challenge:
                    if challenge_callback:
                        challenge_callback("Cloudflare verification detected. Bringing browser to front and waiting for clearance...")

                    # Attempt to restore/unminimize window so challenge is solvable
                    if self._worker_target_id and self._browser:
                        try:
                            cdp = self._browser.new_browser_cdp_session()
                            w = cdp.send("Browser.getWindowForTarget", {"targetId": self._worker_target_id})
                            wid = w.get("windowId")
                            if wid:
                                cdp.send("Browser.setWindowBounds", {"windowId": wid, "bounds": {"windowState": "normal"}})
                        except Exception as cdp_err:
                            logger.debug("Could not restore worker window: %s", cdp_err)

                    # Poll up to 35 seconds for Turnstile / Cloudflare clearance
                    start_t = time.time()
                    while time.time() - start_t < 35:
                        time.sleep(1.5)
                        t = (target_page.title() or "").lower()
                        h = target_page.content()
                        if not any(
                            m in t or m in h.lower()
                            for m in (
                                "just a moment",
                                "additional verification required",
                                "security check",
                                "attention required",
                            )
                        ):
                            if challenge_callback:
                                challenge_callback("Verification cleared! Proceeding with job extraction...")
                            return h

                return target_page.content()

            try:
                page.goto(url, timeout=int(timeout_sec * 1000), wait_until="commit")
                try:
                    page.wait_for_load_state("domcontentloaded", timeout=5000)
                except Exception:
                    pass
                content = _check_and_wait_challenge(page)
                status = 200
            except Exception as e:
                logger.warning("Brave CDP navigation error for %s: %s", url, e)
                # Retry once by recreating worker page
                try:
                    self._close_worker_page()
                    page = self._ensure_worker_page()
                    page.goto(url, timeout=int(timeout_sec * 1000), wait_until="commit")
                    try:
                        page.wait_for_load_state("domcontentloaded", timeout=5000)
                    except Exception:
                        pass
                    content = _check_and_wait_challenge(page)
                    status = 200
                except Exception as e2:
                    logger.error("Brave CDP retry failed for %s: %s", url, e2)
                    raise e2

            content_bytes = content.encode("utf-8", errors="replace")
            response = Response(
                url=url,
                content=content_bytes,
                status=status,
                reason="OK",
                cookies={},
                headers={},
                request_headers={},
            )
            return response

    def fetch_bytes(self, url: str, referer: Optional[str] = None, timeout_sec: float = 8.0) -> Optional[bytes]:
        """Fetch binary content (such as images) using proper image headers."""
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Referer": referer or "https://example-forum.org/",
            "Sec-Fetch-Dest": "image",
            "Sec-Fetch-Mode": "no-cors",
            "Sec-Fetch-Site": "cross-site",
            "Accept": "image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8",
        }

        # 1. Browser context request over Brave CDP FIRST (routes through Brave uVPN extension)
        with self._lock:
            try:
                self.connect()
                resp = self._context.request.get(url, headers=headers, timeout=int(timeout_sec * 1000))
                if resp.status == 200:
                    body = resp.body()
                    from PIL import Image as PILImage
                    from io import BytesIO
                    with PILImage.open(BytesIO(body)) as pil_test:
                        pil_test.verify()
                    return body
            except Exception as e:
                logger.debug("Brave CDP context request failed for %s: %s", url, e)

        # 2. Direct curl_cffi with chrome impersonation as fallback
        try:
            import curl_cffi.requests as curl_requests
            r = curl_requests.get(url, headers=headers, impersonate="chrome120", timeout=min(timeout_sec, 6.0))
            if r.status_code == 200 and r.content and len(r.content) > 100:
                from PIL import Image as PILImage
                from io import BytesIO
                with PILImage.open(BytesIO(r.content)) as pil_test:
                    pil_test.verify()
                return r.content
        except Exception as e:
            logger.debug("curl_cffi fetch_bytes skipped/failed for %s: %s", url, e)

        return None

    def test_connectivity(self, url: str, timeout_sec: float = 6.0) -> bool:
        """Lightweight check to see if target URL or network is reachable via Brave CDP."""
        if not self.is_port_listening(self.cdp_port):
            return False
        with self._lock:
            try:
                self.connect()
                resp = self._context.request.get(url, timeout=int(timeout_sec * 1000))
                return resp.status in (200, 301, 302, 403)
            except Exception:
                return False

    def reconnect(self) -> None:
        """Fully reset session and reconnect to Brave CDP."""
        self.close()
        self.connect()

    def close(self) -> None:
        """Close pages, browser connection, and Playwright session."""
        with self._lock:
            self._close_worker_page()

            try:
                if self._asset_page and not self._asset_page.is_closed():
                    self._asset_page.close()
            except Exception:
                pass
            self._asset_page = None

            try:
                if self._browser and self._browser.is_connected():
                    self._browser.close()
            except Exception:
                pass
            self._browser = None

            try:
                if self._pw:
                    self._pw.stop()
            except Exception:
                pass
            self._pw = None

    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
