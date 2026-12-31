"""Generic adapter driven entirely by YAML SiteProfile configuration."""

from __future__ import annotations

import logging
import re
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse, urljoin
from scrapling import Selector, Fetcher
from app.adapters.base import SiteAdapter
from app.profiles.schema import SiteProfile, SelectorRule
from app.extractors.sizes import parse_torrent_size
from app.extractors.links import normalize_url, canonicalize_url, extract_topic_id
from app.extractors.text import clean_text, parse_date
from app.extractors.resolution import parse_resolution

logger = logging.getLogger(__name__)


def apply_selector_rule(
    sel: Selector,
    rule: Optional[SelectorRule],
    multiple: bool = False,
) -> Optional[str] | List[str]:
    """Execute a SelectorRule supporting CSS/XPath fallbacks, attribute extraction, and regex."""
    if rule is None:
        return [] if multiple else None

    # Gather candidate queries
    css_queries = [rule.css] if isinstance(rule.css, str) else (rule.css or [])
    xpath_queries = [rule.xpath] if isinstance(rule.xpath, str) else (rule.xpath or [])

    elements = []
    if multiple:
        # Collect all matching elements across queries
        for query in css_queries:
            if not query:
                continue
            try:
                found = sel.css(query)
                if found:
                    for el in found:
                        if el not in elements:
                            elements.append(el)
            except Exception as e:
                logger.debug("CSS selector '%s' error: %s", query, e)

        if not elements:
            for query in xpath_queries:
                if not query:
                    continue
                try:
                    found = sel.xpath(query)
                    if found:
                        for el in found:
                            if el not in elements:
                                elements.append(el)
                except Exception as e:
                    logger.debug("XPath selector '%s' error: %s", query, e)
    else:
        # 1. Try CSS selectors in order
        for query in css_queries:
            if not query:
                continue
            try:
                found = sel.css(query)
                if found:
                    elements = found
                    break
            except Exception as e:
                logger.debug("CSS selector '%s' error: %s", query, e)

        # 2. If no result, try XPath fallbacks
        if not elements:
            for query in xpath_queries:
                if not query:
                    continue
                try:
                    found = sel.xpath(query)
                    if found:
                        elements = found
                        break
                except Exception as e:
                    logger.debug("XPath selector '%s' error: %s", query, e)

    if not elements:
        return [] if multiple else rule.fallback_value

    def extract_val(elem: Selector) -> str:
        val = ""
        if rule.attribute:
            val = elem.attrib.get(rule.attribute, "")
        
        # If attribute extraction was requested but missing or empty, check common fallbacks (src, data-src, title, href)
        if not val and rule.attribute:
            for fallback_attr in ("src", "data-src", "data-original", "href", "title"):
                candidate = elem.attrib.get(fallback_attr, "")
                if candidate and candidate.startswith(("http://", "https://", "/")):
                    val = candidate
                    break

        if not val and not rule.attribute:
            val = elem.get_all_text(strip=True) if hasattr(elem, "get_all_text") else elem.text

        if rule.regex and val:
            m = re.search(rule.regex, val)
            if m:
                val = m.group(1) if m.groups() else m.group(0)

        return clean_text(val)

    if multiple:
        results = [extract_val(e) for e in elements]
        return [r for r in results if r]
    else:
        return extract_val(elements[0])


class GenericProfileAdapter(SiteAdapter):
    """Universal adapter executing extraction based on a SiteProfile."""

    def __init__(self, profile: SiteProfile):
        self.profile = profile

    def can_handle(self, url: str) -> bool:
        parsed = urlparse(url)
        domain = parsed.netloc.lower()
        for d in self.profile.domains:
            if d.lower() == domain or domain.endswith("." + d.lower()):
                return True
        return False

    def perform_login(self, username: Optional[str], password: Optional[str]) -> Dict[str, str]:
        """Authenticate against target site if login is configured."""
        auth = self.profile.authentication
        if not auth.required or auth.method != "form" or not auth.login_url or not username or not password:
            return {}

        logger.info("Performing login for profile '%s' at %s (user: %s)...", self.profile.name, auth.login_url, username)
        payload = {
            auth.username_field: username,
            auth.password_field: password,
            **auth.extra_form_fields,
        }

        try:
            res = Fetcher.post(
                auth.login_url,
                data=payload,
                follow_redirects=True,
                timeout=30,
            )
            cookies_dict = {}
            if hasattr(res, "cookies") and res.cookies:
                cookies_dict = dict(res.cookies)

            # Check success indicator if defined
            if auth.success_indicator:
                success_match = res.css(auth.success_indicator) or auth.success_indicator in res.text
                if not success_match:
                    logger.warning("Login response did not match success indicator: %s", auth.success_indicator)
                else:
                    logger.info("Login verified successfully for user: %s", username)

            return cookies_dict
        except Exception as e:
            logger.error("Authentication error during login: %s", e)
            return {}

    def extract_listing(self, selector: Selector, current_url: str) -> Tuple[List[Dict[str, Any]], Optional[str]]:
        """Extract topic records and next-page URL."""
        listing_cfg = self.profile.listing

        # Extract topics
        topics = []
        # If topic_row_selector is defined, extract per row
        if listing_cfg.topic_row_selector:
            rows = selector.css(listing_cfg.topic_row_selector)
            for row in rows:
                link_val = apply_selector_rule(row, listing_cfg.topic_link_selector)
                title = apply_selector_rule(row, SelectorRule(css=listing_cfg.topic_link_selector.css))
                if not link_val:
                    continue

                abs_url = normalize_url(link_val, current_url)
                can_url = canonicalize_url(abs_url)
                external_id = extract_topic_id(abs_url)

                size_text, size_bytes = None, None
                if listing_cfg.listing_size_selector:
                    raw_size = apply_selector_rule(row, listing_cfg.listing_size_selector)
                    size_text, size_bytes = parse_torrent_size(raw_size)

                video_quality = None
                if title:
                    vq_m = re.search(r'\b(DVDRip|HDRip|BDRip|BRRip|WEB-DL|WEBRip|VHSRip|HDTV|1080p|720p|2160p|4K|Remux)\b', title, re.I)
                    if vq_m:
                        video_quality = vq_m.group(1)
                _, res_w, res_h = parse_resolution(video_quality, title)

                topics.append({
                    "title": title or abs_url,
                    "url": abs_url,
                    "canonical_url": can_url,
                    "external_id": external_id,
                    "torrent_size_text": size_text,
                    "torrent_size_bytes": size_bytes,
                    "video_quality": video_quality,
                    "resolution_width": res_w,
                    "resolution_height": res_h,
                })
        else:
            # Direct link selector
            link_elements = selector.css(listing_cfg.topic_link_selector.css) if listing_cfg.topic_link_selector.css else []
            for elem in link_elements:
                link_href = elem.attrib.get("href") or elem.attrib.get("data-href")
                if not link_href:
                    continue
                title_text = clean_text(elem.get_all_text(strip=True))
                abs_url = normalize_url(link_href, current_url)
                can_url = canonicalize_url(abs_url)
                external_id = extract_topic_id(abs_url)

                video_quality = None
                if title_text:
                    vq_m = re.search(r'\b(DVDRip|HDRip|BDRip|BRRip|WEB-DL|WEBRip|VHSRip|HDTV|1080p|720p|2160p|4K|Remux)\b', title_text, re.I)
                    if vq_m:
                        video_quality = vq_m.group(1)
                _, res_w, res_h = parse_resolution(video_quality, title_text)

                topics.append({
                    "title": title_text or abs_url,
                    "url": abs_url,
                    "canonical_url": can_url,
                    "external_id": external_id,
                    "torrent_size_text": None,
                    "torrent_size_bytes": None,
                    "video_quality": video_quality,
                    "resolution_width": res_w,
                    "resolution_height": res_h,
                })

        # Next page link
        next_page_url = None
        if listing_cfg.next_page_selector:
            next_href = apply_selector_rule(selector, listing_cfg.next_page_selector)
            if next_href:
                next_page_url = normalize_url(next_href, current_url)

        return topics, next_page_url

    def extract_topic(self, selector: Selector, current_url: str) -> Dict[str, Any]:
        """Extract detailed metadata from topic page."""
        topic_cfg = self.profile.topic

        # Title
        raw_title = apply_selector_rule(selector, topic_cfg.title_selector) or ""
        title = clean_text(raw_title)

        # Torrent Size
        size_text, size_bytes = None, None
        if topic_cfg.torrent_size_selector:
            raw_size = apply_selector_rule(selector, topic_cfg.torrent_size_selector)
            size_text, size_bytes = parse_torrent_size(raw_size)

        # Images
        image_urls = []
        if topic_cfg.image_selector:
            raw_imgs = apply_selector_rule(selector, topic_cfg.image_selector, multiple=True)
            if isinstance(raw_imgs, list):
                for img in raw_imgs:
                    abs_img = urljoin(current_url, img)
                    if abs_img.startswith(("http://", "https://")) and abs_img not in image_urls:
                        lower_url = abs_img.lower()
                        if any(bad in lower_url for bad in ("/ranks/", "/smiles/", "/avatars/", "/pic/", "icon_", "clear.gif")):
                            continue
                        if not any(ext in lower_url for ext in (".jpg", ".jpeg", ".png", ".webp", ".bmp", "fastpic", "imageban", "imgbox", "imageshack", "postimg")):
                            continue
                        image_urls.append(abs_img)

        # Author & Dates
        author = apply_selector_rule(selector, topic_cfg.author_selector) if topic_cfg.author_selector else None
        date_str = apply_selector_rule(selector, topic_cfg.date_selector) if topic_cfg.date_selector else None
        parsed_date = parse_date(date_str) if date_str else None
        category = apply_selector_rule(selector, topic_cfg.category_selector) if topic_cfg.category_selector else None

        # Content Text archival
        content_text = None
        raw_uncleaned_text = ""
        if topic_cfg.content_selector:
            for q in (topic_cfg.content_selector.css or []):
                try:
                    elems = selector.css(q)
                    if elems:
                        raw_uncleaned_text = elems[0].get_all_text() if hasattr(elems[0], "get_all_text") else elems[0].text
                        break
                except Exception:
                    pass
            raw_content = apply_selector_rule(selector, topic_cfg.content_selector)
            if raw_content:
                content_text = clean_text(raw_content)
        if not content_text:
            for fallback_sel in (".post_body", ".message-content", ".post-content", "#topic_content", "article"):
                try:
                    elems = selector.css(fallback_sel)
                    if elems:
                        raw_uncleaned_text = elems[0].get_all_text() if hasattr(elems[0], "get_all_text") else elems[0].text
                        content_text = clean_text(elems[0].get_all_text(strip=True))
                        break
                except Exception:
                    pass

        # Extract video quality and video specs from raw uncleaned text or content text
        video_quality = None
        video_specs = None
        text_source = raw_uncleaned_text or content_text or ""
        if text_source:
            vq_match = re.search(r'(?:Качество\s*(?:видео)?|Video\s*quality)\s*:\s*([^\r\n]+)', text_source, re.I)
            if vq_match:
                video_quality = clean_text(vq_match.group(1))

            vs_match = re.search(r'(?:^|\n)\s*(?:Видео|Video)\s*:\s*([^\r\n]+)', text_source, re.I)
            if vs_match:
                video_specs = clean_text(vs_match.group(1))

        if not video_quality and title:
            vq_title = re.search(r'\b(DVDRip|HDRip|BDRip|BRRip|WEB-DL|WEBRip|VHSRip|HDTV|1080p|720p|2160p|4K|Remux)\b', title, re.I)
            if vq_title:
                video_quality = vq_title.group(1)

        _, res_width, res_height = parse_resolution(video_specs, video_quality, title)
        cover_image_url = image_urls[0] if image_urls else None

        return {
            "title": title,
            "url": current_url,
            "canonical_url": canonicalize_url(current_url),
            "external_id": extract_topic_id(current_url),
            "torrent_size_text": size_text,
            "torrent_size_bytes": size_bytes,
            "image_urls": image_urls,
            "cover_image_url": cover_image_url,
            "video_quality": video_quality,
            "video_specs": video_specs,
            "resolution_width": res_width,
            "resolution_height": res_height,
            "author": author,
            "category": category,
            "content_text": content_text,
            "created_at_site": parsed_date,
        }
