"""Jobs crawler for localized Indeed search pages with anti-bot bypass."""

from __future__ import annotations

import json
import logging
import re
import time
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional
from urllib.parse import urljoin, parse_qs, urlparse

from scrapling import Fetcher, Selector
from app.database.job_repository import JobRepository
from app.jobs.country_registry import CountryInfo
from app.jobs.query_builder import (
    build_indeed_url,
    classify_role,
    extract_industry_tags,
    extract_software_tags,
    extract_visa_tags,
    parse_relative_posted_date,
)

logger = logging.getLogger(__name__)


class JobsCrawler:
    """Executes searches against Indeed portals and stores structured job records."""

    def __init__(self, repository: Optional[JobRepository] = None):
        self.repo = repository or JobRepository()
        self.is_cancelled = False

    def cancel(self) -> None:
        self.is_cancelled = True

    def crawl_search(
        self,
        country: CountryInfo,
        role: Optional[str] = None,
        industry: Optional[str] = None,
        software: Optional[str] = None,
        custom_query: Optional[str] = None,
        location: Optional[str] = None,
        date_range: Optional[str | int] = None,
        visa_only: bool = False,
        portal: str = "all",
        max_pages: int = 2,
        use_brave_browser: bool = False,
        status_callback: Optional[Callable[[str], None]] = None,
    ) -> Dict[str, int]:
        """Crawl Indeed and/or JobLeads search results for a specific country and query."""
        self.is_cancelled = False
        stats = {"discovered": 0, "new": 0, "updated": 0, "pages": 0}

        def report(msg: str):
            logger.info(msg)
            if status_callback:
                status_callback(msg)

        report(f"Starting job search for {country.name} (Portal: {portal.title()})...")

        from app.crawler.brave_bridge import BraveBridge

        # Auto-detect if browser bridge is listening, or launch if requested
        is_port_open = BraveBridge.is_port_listening(timeout=0.4)
        if not is_port_open and use_brave_browser:
            report("Launching browser bridge on port 9222...")
            ok, launch_msg = BraveBridge.launch_brave()
            if ok:
                is_port_open = True
                report(f"Browser bridge active: {launch_msg}")
            else:
                report("Browser bridge unavailable; using automated stealth anti-bot engine.")

        use_brave = is_port_open
        bridge = BraveBridge() if use_brave else None

        try:
            # 1. Crawl Indeed (if requested)
            if portal.lower() in ("indeed", "all", "both"):
                for page_idx in range(max_pages):
                    if self.is_cancelled:
                        report("Search cancelled by user.")
                        break

                    start_offset = page_idx * 10
                    url = build_indeed_url(
                        country=country,
                        role=role,
                        industry=industry,
                        software=software,
                        custom_query=custom_query,
                        location=location,
                        start=start_offset,
                        fromage=date_range,
                        visa_only=visa_only,
                    )

                    engine_name = "Brave Browser Bridge" if use_brave else "Stealth Anti-Bot Engine"
                    report(f"[{country.code}] Crawling page {page_idx + 1}/{max_pages} via {engine_name}...")

                    res = None
                    if use_brave and bridge:
                        try:
                            res = bridge.fetch_response(url, timeout_sec=25, challenge_callback=report)
                        except Exception as be:
                            logger.warning("Brave CDP fetch failed on %s: %s, falling back to stealth engine", url, be)

                    raw_html = (res.body.decode("utf-8", errors="replace") if hasattr(res, "body") and res.body else "") if res else ""
                    is_blocked = (
                        not res
                        or res.status != 200
                        or not raw_html
                        or "cf-turnstile-response" in raw_html
                        or "additional verification required" in raw_html.lower()
                    )

                    if is_blocked:
                        try:
                            report(f"[{country.code}] Solving anti-bot security verification for page {page_idx + 1}...")
                            from concurrent.futures import ThreadPoolExecutor
                            from scrapling import StealthyFetcher

                            def _do_fetch():
                                return StealthyFetcher.fetch(url, solve_cloudflare=True, headless=False, timeout=35000)

                            with ThreadPoolExecutor(max_workers=1) as pool:
                                res = pool.submit(_do_fetch).result()
                        except Exception as se:
                            logger.warning("StealthyFetcher failed on %s: %s, attempting direct fetch", url, se)

                    if not res or res.status != 200:
                        try:
                            res = Fetcher.get(url, timeout=20, follow_redirects=True)
                        except Exception as fe:
                            report(f"Error fetching page {page_idx + 1}: {fe}")
                            break

                    if not res or res.status != 200:
                        report(f"Failed to load search results: HTTP {res.status if res else 'Unknown'}")
                        break

                    stats["pages"] += 1
                    page_jobs = self.parse_job_cards(res, country)
                    if not page_jobs:
                        report(f"No additional jobs found on page {page_idx + 1}.")
                        break

                    for job_data in page_jobs:
                        stats["discovered"] += 1
                        _, created = self.repo.upsert_job(job_data)
                        if created:
                            stats["new"] += 1
                        else:
                            stats["updated"] += 1

                    report(
                        f"[{country.code}] Page {page_idx + 1} processed: +{len(page_jobs)} jobs (Total new: {stats['new']})"
                    )

                    # Politeness delay
                    time.sleep(1.5)

            # 2. Crawl JobLeads (if requested)
            if not self.is_cancelled and portal.lower() in ("jobleads", "all", "both"):
                report(f"[{country.code}] Crawling JobLeads.com for executive & management roles...")
                from app.jobs.jobleads_crawler import build_jobleads_url, parse_jobleads_cards
                jl_url = build_jobleads_url(
                    country=country,
                    role=role,
                    industry=industry,
                    software=software,
                    custom_query=custom_query,
                    location=location,
                    visa_only=visa_only,
                )
                try:
                    res_jl = None
                    if use_brave and bridge:
                        try:
                            res_jl = bridge.fetch_response(jl_url, timeout_sec=20)
                        except Exception:
                            res_jl = None
                    if not res_jl or res_jl.status != 200:
                        res_jl = Fetcher.get(jl_url, timeout=15, follow_redirects=True)

                    if res_jl and res_jl.status == 200:
                        raw_b = res_jl.body if hasattr(res_jl, "body") and res_jl.body else b""
                        decoded_html = raw_b.decode("utf-8", errors="replace") if raw_b else getattr(res_jl, "text", "")
                        if decoded_html:
                            sel_jl = Selector(decoded_html)
                            jl_jobs = parse_jobleads_cards(sel_jl, country)
                            jl_new = 0
                            for j_data in jl_jobs:
                                stats["discovered"] += 1
                                _, created = self.repo.upsert_job(j_data)
                                if created:
                                    stats["new"] += 1
                                    jl_new += 1
                                else:
                                    stats["updated"] += 1
                            report(f"[{country.code}] JobLeads: Found {len(jl_jobs)} management jobs (New: {jl_new})")
                except Exception as jle:
                    logger.warning("JobLeads crawl error: %s", jle)
                    report(f"[{country.code}] JobLeads notice: {jle}")

        finally:
            if bridge:
                bridge.close()

        if stats["discovered"] == 0:
            report(
                f"Search complete for {country.name}: 0 jobs found. Tip: Try launching Browser Bridge (Port 9222) or using broader search terms."
            )
        else:
            report(
                f"Search complete for {country.name}! Found: {stats['discovered']} (New: {stats['new']}, Updated: {stats['updated']})"
            )
        return stats

    def parse_job_cards(self, selector: Selector, country: CountryInfo) -> List[Dict[str, Any]]:
        """Extract structured job entries from Indeed search HTML with deduplication.
        
        Uses a dual-strategy approach:
        1. Fast, highly structured JSON extraction from window.mosaic.providerData["mosaic-provider-jobcards"]
           which contains exact post dates, relative time, and full card metadata.
        2. Robust DOM CSS selector extraction as fallback.
        """
        jobs: List[Dict[str, Any]] = []
        seen_jks = set()

        # Strategy 1: Extract from embedded mosaic JSON
        raw_html = ""
        if hasattr(selector, "text") and selector.text:
            raw_html = selector.text
        elif hasattr(selector, "body") and selector.body:
            raw_html = selector.body.decode("utf-8", errors="replace") if isinstance(selector.body, bytes) else str(selector.body)
        elif hasattr(selector, "html") and selector.html:
            raw_html = selector.html

        if raw_html:
            try:
                mosaic_match = re.search(
                    r'window\.mosaic\.providerData\["mosaic-provider-jobcards"\]\s*=\s*(\{.+?\});\s*(?:window\.mosaic|\<\/script\>|window\.)',
                    raw_html,
                    re.DOTALL,
                )
                if not mosaic_match:
                    mosaic_match = re.search(
                        r'window\.mosaic\.providerData\["mosaic-provider-jobcards"\]\s*=\s*(\{.+?\});',
                        raw_html,
                        re.DOTALL,
                    )
                if mosaic_match:
                    mosaic_data = json.loads(mosaic_match.group(1))
                    job_results = (
                        mosaic_data.get("metaData", {})
                        .get("mosaicProviderJobCardsModel", {})
                        .get("results", [])
                    )
                    if not job_results:
                        job_results = mosaic_data.get("results", [])

                    for item in job_results:
                        jk = item.get("jobkey")
                        if not jk or jk in seen_jks:
                            continue
                        seen_jks.add(jk)

                        title = item.get("title") or item.get("displayTitle") or ""
                        if not title:
                            continue

                        company = item.get("company") or "Confidential"
                        location = item.get("formattedLocation") or country.name

                        # Salary extraction from JSON
                        salary_text = None
                        sal_obj = item.get("extractedSalary") or item.get("estimatedSalary")
                        if isinstance(sal_obj, dict):
                            s_min = sal_obj.get("min")
                            s_max = sal_obj.get("max")
                            s_type = sal_obj.get("type", "")
                            if s_min and s_max:
                                salary_text = f"${s_min:,.0f} - ${s_max:,.0f} {s_type}".strip()
                            elif s_min:
                                salary_text = f"${s_min:,.0f} {s_type}".strip()
                        elif isinstance(sal_obj, str):
                            salary_text = sal_obj

                        snippet_raw = item.get("snippet", "")
                        desc = re.sub(r"<[^>]+>", " ", snippet_raw).strip()

                        # Post date & pubDate extraction
                        posted_date_text = item.get("formattedRelativeTime")
                        pub_date_ms = item.get("pubDate")
                        parsed_posted_dt = None
                        if pub_date_ms and isinstance(pub_date_ms, (int, float)):
                            try:
                                parsed_posted_dt = datetime.utcfromtimestamp(pub_date_ms / 1000.0)
                            except Exception:
                                parsed_posted_dt = None
                        if not parsed_posted_dt and posted_date_text:
                            parsed_posted_dt = parse_relative_posted_date(posted_date_text)

                        # Auto-tagging & Visa sponsorship
                        role_category = classify_role(title, desc)
                        industry_tags = extract_industry_tags(title, desc)
                        software_tags = extract_software_tags(title, desc)
                        is_sponsored, visa_tag_str = extract_visa_tags(title, desc)

                        jobs.append({
                            "job_key": jk,
                            "title": title,
                            "company": company,
                            "location": location,
                            "country": country.name,
                            "continent": country.continent,
                            "role_category": role_category,
                            "industry_tags": ", ".join(industry_tags),
                            "software_tags": ", ".join(software_tags) if software_tags else None,
                            "visa_sponsorship": is_sponsored,
                            "visa_tags": visa_tag_str,
                            "salary_text": salary_text,
                            "url": f"{country.base_url}/viewjob?jk={jk}",
                            "source_domain": country.indeed_domain,
                            "description": desc or title,
                            "status": "DISCOVERED",
                            "posted_date_text": posted_date_text,
                            "posted_date": parsed_posted_dt,
                        })
            except Exception as je:
                logger.debug("Failed parsing embedded mosaic JSON: %s", je)

        # Strategy 2: Target card DOM containers for any remaining/standalone cards
        cards = selector.css("div.job_seen_beacon, div.cardOutline, td.resultContent, tr.jobSearchTableRow")
        if not cards:
            cards = selector.css("div[data-jk]")

        for card in cards:
            # 1. Job Key
            jk = card.attrib.get("data-jk")
            if not jk:
                link_elem = card.css("a.jcs-JobTitle, a[id^='job_'], a[href*='jk=']")
                if link_elem:
                    href = link_elem[0].attrib.get("href", "")
                    jk_match = re.search(r"[?&]jk=([a-f0-9]+)", href)
                    if jk_match:
                        jk = jk_match.group(1)
                    else:
                        jk = link_elem[0].attrib.get("data-jk", "")

            if not jk or jk in seen_jks:
                continue
            seen_jks.add(jk)

            # 2. Title
            title = ""
            title_elem = card.css("h2.jobTitle a span, h2.jobTitle a, a.jcs-JobTitle")
            if title_elem:
                title = title_elem[0].get_all_text(strip=True)
            if not title:
                t_any = card.css("h2.jobTitle")
                if t_any:
                    title = t_any[0].get_all_text(strip=True)

            if not title:
                continue

            # 3. Company
            company = ""
            comp_elem = card.css("span[data-testid='company-name'], .companyName")
            if comp_elem:
                company = comp_elem[0].get_all_text(strip=True)

            # 4. Location
            location = ""
            loc_elem = card.css("div[data-testid='text-location'], .companyLocation")
            if loc_elem:
                location = loc_elem[0].get_all_text(strip=True)
            if not location:
                location = country.name

            # 5. Salary
            salary_text = None
            sal_elem = card.css(
                "div.salary-snippet-container, div.metadata.salary-snippet-container, div[data-testid='attribute_snippet_testid']"
            )
            if sal_elem:
                raw_sal = sal_elem[0].get_all_text(strip=True)
                if any(c in raw_sal for c in ("$", "£", "€", "AED", "SAR", "QAR", "year", "month", "hour", "an")):
                    salary_text = raw_sal

            # 6. Description / Snippet
            desc = ""
            desc_elem = card.css("div.job-snippet, .underShelfFooter, ul")
            if desc_elem:
                desc = desc_elem[0].get_all_text(strip=True)

            # 7. Date
            posted_date_text = None
            date_candidates = card.css(
                "span.date, span[data-testid='myJobsStateDate'], span[data-testid*='date'], span[class*='date'], span[class*='Date']"
            )
            for de in date_candidates:
                t = de.get_all_text(strip=True)
                if any(k in t.lower() for k in ("posted", "today", "day", "hour", "ago", "active", "il y a", "vor", "hace", "منذ", "يوم")):
                    posted_date_text = t
                    break
            if not posted_date_text and date_candidates:
                posted_date_text = date_candidates[0].get_all_text(strip=True)

            if not posted_date_text:
                full_card_text = card.get_all_text(strip=True)
                for line in full_card_text.split("\n"):
                    l_str = line.strip()
                    if any(k in l_str.lower() for k in ("posted", "active", "just posted", "today", "days ago", "hours ago")):
                        posted_date_text = l_str
                        break

            parsed_posted_dt = parse_relative_posted_date(posted_date_text)

            # 8. URL
            job_url = f"{country.base_url}/viewjob?jk={jk}"

            # Auto-tagging & Visa sponsorship
            role_category = classify_role(title, desc)
            industry_tags = extract_industry_tags(title, desc)
            industry_str = ", ".join(industry_tags)
            software_tags = extract_software_tags(title, desc)
            software_str = ", ".join(software_tags) if software_tags else None
            is_sponsored, visa_tag_str = extract_visa_tags(title, desc)

            jobs.append({
                "job_key": jk,
                "title": title,
                "company": company or "Confidential",
                "location": location,
                "country": country.name,
                "continent": country.continent,
                "role_category": role_category,
                "industry_tags": industry_str,
                "software_tags": software_str,
                "visa_sponsorship": is_sponsored,
                "visa_tags": visa_tag_str,
                "salary_text": salary_text,
                "url": job_url,
                "source_domain": country.indeed_domain,
                "description": desc or title,
                "status": "DISCOVERED",
                "posted_date_text": posted_date_text,
                "posted_date": parsed_posted_dt,
            })

        return jobs
