"""Automatic site structure detection, pattern analysis, and profile matching."""

from __future__ import annotations

from typing import Optional, Dict, Any
from urllib.parse import urlparse
from scrapling import Selector
from app.profiles.loader import ProfileLoader


class SiteDetector:
    """Analyzes a URL or response DOM to detect forum/listing characteristics and suggest profiles."""

    def __init__(self, profile_loader: Optional[ProfileLoader] = None):
        self.profile_loader = profile_loader or ProfileLoader()

    def analyze_url(self, url: str) -> Dict[str, Any]:
        """Fast offline heuristic analysis based on URL structure."""
        parsed = urlparse(url)
        domain = parsed.netloc.lower()
        path = parsed.path.lower()
        query = parsed.query.lower()

        # Check existing profile match
        matched_profile = self.profile_loader.find_by_domain(domain)

        is_forum_pattern = any(x in path or x in query for x in ["forum", "viewforum", "viewtopic", "threads", "board"])
        is_topic_pattern = any(x in path or x in query for x in ["viewtopic", "t=", "thread-"])

        page_type = "Forum/Listing" if is_forum_pattern and not is_topic_pattern else ("Topic/Detail" if is_topic_pattern else "Web Page")
        confidence = 90 if matched_profile else (70 if is_forum_pattern else 40)

        confidence_label = "High" if confidence >= 80 else ("Medium" if confidence >= 50 else "Low")

        return {
            "domain": domain,
            "page_type": page_type,
            "matched_profile_name": matched_profile.name if matched_profile else None,
            "confidence": confidence,
            "confidence_label": confidence_label,
            "authentication_required": matched_profile.authentication.required if matched_profile else False,
        }

    def analyze_dom(self, selector: Selector, url: str) -> Dict[str, Any]:
        """Deep DOM inspection on fetched HTML to discover pagination, forms, and topic links."""
        info = self.analyze_url(url)

        # Detect pagination elements
        has_pagination = bool(
            selector.css(".pagination, .paginator, .pages, .nav-pages, a[rel='next'], a:contains('Next'), a:contains('След')")
            or selector.xpath("//a[contains(text(), 'Next') or contains(text(), '»') or contains(text(), 'След')]")
        )

        # Detect login requirement or forms
        has_login_form = bool(
            selector.css("form input[type='password'], form#login, form.login-form")
        )

        # Detect topic links
        topic_links = selector.css("a[href*='viewtopic.php'], a[href*='/threads/'], a[href*='/topic/'], .topictitle, .topic-title a")

        info["pagination_detected"] = has_pagination
        info["login_form_present"] = has_login_form
        info["potential_topic_links_count"] = len(topic_links)

        return info

    def probe_url(
        self,
        url: str,
        proxy: Optional[str] = None,
        timeout: float = 10.0,
        use_brave: bool = False,
    ) -> Dict[str, Any]:
        """Fetch the live URL and perform deep DOM inspection."""
        try:
            if use_brave:
                from app.crawler.brave_bridge import BraveBridge
                bridge = BraveBridge()
                try:
                    res = bridge.fetch_response(url, timeout_sec=timeout)
                finally:
                    bridge.close()
            else:
                from scrapling import Fetcher
                res = Fetcher.get(url, proxy=proxy, timeout=timeout, follow_redirects=True)

            if res and res.status == 200:
                result = self.analyze_dom(res, url)
                result["http_status"] = 200
                return result
            else:
                info = self.analyze_url(url)
                status = res.status if res else 0
                info["http_status"] = status
                info["error"] = f"HTTP {status}"
                return info
        except Exception as e:
            info = self.analyze_url(url)
            info["error"] = str(e)
            return info

