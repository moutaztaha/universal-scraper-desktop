"""Italy Jobs & Work Visa Intelligence Crawler Engine using Scrapling."""

from __future__ import annotations

import html
import hashlib
import json
import logging
import os
import sys
from pathlib import Path
import re
import time
from typing import Any, Callable, Dict, List, Optional
from urllib.parse import urljoin, quote_plus
from datetime import datetime

from scrapling import Fetcher, StealthyFetcher
from app.jobs.italy_query_builder import (
    SearchQueryPlan,
    build_indeed_italy_url,
    build_jobleads_italy_url,
    classify_italian_role,
    extract_software_tags,
    extract_machinery_tags,
)
from app.jobs.italy_sponsorship_engine import (
    assess_sponsorship_evidence,
    compute_candidate_match_score,
)
from app.database.italy_repository import ItalyRepository

logger = logging.getLogger(__name__)


def _first(node: Any, selector: str) -> Any:
    matches = node.css(selector)
    return matches[0] if matches else None


def _response_error(response: Any) -> Optional[str]:
    if response is None:
        return "No response received"
    if response.status != 200:
        return f"HTTP {response.status} (portal refused the request)"
    text = response.get_all_text(separator=" ", strip=True).lower()
    if any(marker in text for marker in (
        "verifica richiesta", "traffico insolito", "verify you are human",
        "just a moment", "checking your browser", "additional verification required",
        "security check", "attention required",
    )):
        return "Portal returned an anti-bot verification page; open it in Brave to verify access"
    return None



class ItalyJobsCrawler:
    """Specialized scraper for Italian furniture, joinery, and woodworking vacancies."""

    def __init__(self, repo: Optional[ItalyRepository] = None):
        self.repo = repo or ItalyRepository()
        self.is_cancelled = False

    def cancel(self) -> None:
        self.is_cancelled = True

    def crawl_plan(
        self,
        query_plan: SearchQueryPlan,
        portals: Optional[List[str]] = None,
        max_pages: int = 2,
        use_brave_browser: bool = False,
        status_callback: Optional[Callable[[str], None]] = None,
    ) -> Dict[str, Any]:
        """Execute a search query plan across selected Italian portals."""
        target_portals = [p.lower() for p in (portals or ["indeed", "jobleads", "careerjet"])]

        stats = {
            "query": query_plan.display_query,
            "discovered": 0,
            "new": 0,
            "updated": 0,
            "pages": 0,
            "errors": 0,
            "start_time": datetime.utcnow(),
        }

        def report(msg: str):
            logger.info(msg)
            if any(marker in msg.lower() for marker in ("request error", "extraction error", "failed", "http ", "verification page")):
                stats["last_error"] = msg
            if status_callback:
                status_callback(msg)

        report(f"Starting Italian job search: {query_plan.display_query}...")

        for portal, crawl in (
            ("indeed", lambda: self._crawl_indeed_italy(query_plan, max_pages, use_brave_browser, report, stats)),
            ("jobleads", lambda: self._crawl_jobleads_italy(query_plan, report, stats)),
            ("careerjet", lambda: self._crawl_careerjet_italy(query_plan, report, stats)),
        ):
            if self.is_cancelled:
                break
            if any(portal in name for name in target_portals):
                try:
                    crawl()
                except Exception as exc:
                    stats["errors"] += 1
                    report(f"[{portal.title()} Italy] Search failed: {exc}")
                    logger.exception("Italy portal search failed")

        # Log search run to database
        stats["end_time"] = datetime.utcnow()
        try:
            self.repo.log_search_run({
                "query_text": query_plan.display_query,
                "category_code": query_plan.category_code,
                "region": query_plan.region,
                "source_name": ", ".join(target_portals).title(),
                "start_time": stats["start_time"],
                "end_time": stats["end_time"],
                "results_found": stats["discovered"],
                "new_jobs": stats["new"],
                "duplicate_jobs": stats["updated"],
                "failed_requests": stats["errors"],
                "status": "CANCELLED" if self.is_cancelled else ("FAILED" if stats["errors"] and not stats["discovered"] else "PARTIAL" if stats["errors"] else "SUCCESS"),
            })
        except Exception as log_err:
            logger.debug("Could not log search run: %s", log_err)

        report(f"Search complete for '{query_plan.display_query}': {stats['new']} new jobs saved, {stats['updated']} refreshed; {stats['errors']} errors.")
        return stats

    # --------------------------------------------------------------------------
    # Indeed Italy Crawler
    # --------------------------------------------------------------------------
    def _crawl_indeed_italy(
        self,
        query_plan: SearchQueryPlan,
        max_pages: int,
        use_brave: bool,
        report: Callable[[str], None],
        stats: Dict[str, Any],
    ) -> None:
        from app.crawler.brave_bridge import BraveBridge

        is_brave_ready = BraveBridge.is_port_listening(timeout=0.4)
        if use_brave and not is_brave_ready:
            ok, msg = BraveBridge.launch_brave()
            if ok:
                is_brave_ready = True
                report("Brave CDP bridge active on port 9222.")

        bridge = BraveBridge() if is_brave_ready else None

        candidate_profile = self.repo.get_or_create_candidate_profile()

        for page in range(max_pages):
            if self.is_cancelled:
                report("Search cancelled by user.")
                break

            start_offset = page * 10
            url = build_indeed_italy_url(
                query=query_plan.query_string,
                location=query_plan.region if query_plan.region != "All Italy (Nationwide)" else "Italia",
                start=start_offset,
            )

            report(f"[Indeed Italy] Fetching page {page + 1}/{max_pages} for '{query_plan.query_string}'...")

            res = None
            if bridge:
                try:
                    res = bridge.fetch_response(url, timeout_sec=20, challenge_callback=report)
                except Exception as be:
                    logger.debug("Brave fetch failed: %s, fallback to Fetcher", be)

            # Use the browser fetcher for blocked or challenge responses, including
            # verification HTML served with HTTP 200. Plain HTTP cannot render it.
            if _response_error(res):
                if self.is_cancelled:
                    break
                try:
                    report("[Indeed Italy] Loading search with Scrapling stealth browser and Cloudflare handling...")
                    # Frozen Playwright defaults to a nonexistent bundled browser.
                    # Use the same installed browser cache as development runs.
                    if getattr(sys, "frozen", False) and os.name == "nt":
                        cache = Path(os.environ.get("LOCALAPPDATA", "")) / "ms-playwright"
                        if cache.is_dir():
                            os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(cache))
                    res = StealthyFetcher.fetch(
                        url, solve_cloudflare=True, headless=False, timeout=35000,
                    )
                except Exception as exc:
                    report(f"[Indeed Italy] Stealth browser failed: {exc}")
                    stats["errors"] += 1
                    break

            error = _response_error(res)
            if error:
                report(f"[Indeed Italy] {error}")
                stats["errors"] += 1
                break

            stats["pages"] += 1
            jobs = self._parse_indeed_cards(res, query_plan, candidate_profile)
            if not jobs:
                report(f"[Indeed Italy] No further postings found on page {page + 1}.")
                break

            for job_data in jobs:
                stats["discovered"] += 1
                _, created = self.repo.upsert_job(job_data)
                if created:
                    stats["new"] += 1
                else:
                    stats["updated"] += 1

            report(f"[Indeed Italy] Page {page + 1} processed: +{len(jobs)} jobs (Total new: {stats['new']})")
            time.sleep(1.5)

    def _parse_indeed_cards(
        self,
        response: Any,
        query_plan: SearchQueryPlan,
        profile: Any,
    ) -> List[Dict[str, Any]]:
        jobs = []
        body = getattr(response, "body", b"") or b""
        raw_body = body.decode("utf-8", errors="replace") if isinstance(body, bytes) else body

        # 1. Parse via Embedded Mosaic JSON
        mosaic_jobs = self._extract_indeed_mosaic_json(raw_body, query_plan, profile)
        if mosaic_jobs:
            return mosaic_jobs

        # 2. HTML CSS Selector Fallback
        cards = response.css("div.job_seen_beacon, td.resultContent, div[data-testid='job-card']")
        for card in cards:
            title_node = _first(card, "h2.jobTitle a, a[data-jk], h2 a")
            if not title_node:
                continue

            title = title_node.get_all_text(separator=" ", strip=True)
            job_key = title_node.attrib.get("data-jk", "")
            href = title_node.attrib.get("href", "")
            job_url = urljoin("https://it.indeed.com", href) if href else ""
            if not job_key and "jk=" in job_url:
                job_key = job_url.split("jk=")[-1].split("&")[0]

            if not job_key:
                job_key = f"indeed_it_{hashlib.sha256((title + job_url).encode()).hexdigest()}"

            company_node = _first(card, "[data-testid='company-name'], span.companyName, span.css-63koeb")
            company = company_node.get_all_text(separator=" ", strip=True) if company_node else "Azienda del Settore Arredo"

            loc_node = _first(card, "[data-testid='text-location'], div.companyLocation")
            loc_text = loc_node.get_all_text(separator=" ", strip=True) if loc_node else query_plan.region

            snippet_node = _first(card, "div.job-snippet, ul.css-1yag64u")
            snippet = snippet_node.get_all_text(separator=" ", strip=True) if snippet_node else ""

            # Analysis
            cat_code, role_norm = classify_italian_role(title)
            sw_tags = extract_software_tags(f"{title} {snippet}")
            mach_tags = extract_machinery_tags(f"{title} {snippet}")
            spons_assess = assess_sponsorship_evidence(f"{title} {snippet}", title, company)
            match_score, breakdown, priority = compute_candidate_match_score(
                title, snippet, company, query_plan.region, profile
            )

            job_dict = {
                "job_key": job_key,
                "title": title,
                "original_title": title,
                "company": company,
                "location_text": loc_text,
                "region": query_plan.region if query_plan.region != "All Italy (Nationwide)" else "Veneto",
                "country": "Italy",
                "source": "Indeed Italy",
                "source_url": job_url or build_indeed_italy_url(title),
                "category_code": query_plan.category_code or cat_code,
                "role_normalized": role_norm,
                "software_tags": ", ".join(sw_tags) if sw_tags else None,
                "machinery_tags": ", ".join(mach_tags) if mach_tags else None,
                "description_it": snippet,
                "sponsorship_status": spons_assess.status,
                "sponsorship_confidence": spons_assess.confidence,
                "sponsorship_reason": spons_assess.reason,
                "sponsorship_evidence_excerpt": spons_assess.evidence_excerpt,
                "candidate_match_score": match_score,
                "match_score_breakdown": breakdown,
                "priority_level": priority,
                "posted_date": datetime.utcnow(),
            }
            jobs.append(job_dict)

        return jobs

    def _extract_indeed_mosaic_json(
        self,
        html_text: str,
        query_plan: SearchQueryPlan,
        profile: Any,
    ) -> List[Dict[str, Any]]:
        results = []
        pattern = r'window\.mosaic\.providerData\["mosaic-provider-jobcards"\]\s*=\s*(\{.*?\});'
        m = re.search(pattern, html_text, re.DOTALL)
        if not m:
            return results

        try:
            data = json.loads(m.group(1))
            cards = data.get("metaData", {}).get("mosaicProviderJobCardsModel", {}).get("results", [])
            for c in cards:
                jk = c.get("jobkey")
                title = c.get("title")
                if not jk or not title:
                    continue

                company = c.get("company", "Azienda del Settore Legno-Arredo")
                loc = c.get("formattedLocation", query_plan.region)
                snip = html.unescape(c.get("snippet", "")).replace("<b>", "").replace("</b>", "").strip()
                link = f"https://it.indeed.com/viewjob?jk={jk}"

                cat_code, role_norm = classify_italian_role(title)
                sw_tags = extract_software_tags(f"{title} {snip}")
                mach_tags = extract_machinery_tags(f"{title} {snip}")
                spons_assess = assess_sponsorship_evidence(f"{title} {snip}", title, company)
                match_score, breakdown, priority = compute_candidate_match_score(
                    title, snip, company, query_plan.region, profile
                )

                results.append({
                    "job_key": f"indeed_it_{jk}",
                    "title": title,
                    "original_title": title,
                    "company": company,
                    "location_text": loc,
                    "region": query_plan.region if query_plan.region != "All Italy (Nationwide)" else "Veneto",
                    "country": "Italy",
                    "source": "Indeed Italy",
                    "source_url": link,
                    "category_code": query_plan.category_code or cat_code,
                    "role_normalized": role_norm,
                    "software_tags": ", ".join(sw_tags) if sw_tags else None,
                    "machinery_tags": ", ".join(mach_tags) if mach_tags else None,
                    "description_it": snip,
                    "sponsorship_status": spons_assess.status,
                    "sponsorship_confidence": spons_assess.confidence,
                    "sponsorship_reason": spons_assess.reason,
                    "sponsorship_evidence_excerpt": spons_assess.evidence_excerpt,
                    "candidate_match_score": match_score,
                    "match_score_breakdown": breakdown,
                    "priority_level": priority,
                    "posted_date": datetime.utcnow(),
                })
        except Exception as err:
            logger.debug("Error parsing Indeed mosaic JSON: %s", err)

        return results

    # --------------------------------------------------------------------------
    # JobLeads Italy Crawler
    # --------------------------------------------------------------------------
    def _crawl_jobleads_italy(
        self,
        query_plan: SearchQueryPlan,
        report: Callable[[str], None],
        stats: Dict[str, Any],
    ) -> None:
        url = build_jobleads_italy_url(query_plan.query_string, query_plan.region)
        report(f"[JobLeads Italy] Querying executive portal for '{query_plan.query_string}'...")

        try:
            res = Fetcher.get(url, timeout=15, follow_redirects=True)
            error = _response_error(res)
            if error:
                report(f"[JobLeads Italy] {error}")
                stats["errors"] += 1
                return

            stats["pages"] += 1
            candidate_profile = self.repo.get_or_create_candidate_profile()
            cards = res.css("[data-testid='search-job-card'], article")
            count = 0
            for card in cards:
                title_node = _first(card, "a[data-testid='search-job-card-link'], h2 a, a[data-testid='search-job-card-title']")
                if not title_node:
                    continue

                title = title_node.get_all_text(separator=" ", strip=True)
                href = title_node.attrib.get("href", "")
                link = urljoin("https://www.jobleads.com", href) if href else url

                company_node = _first(card, "[data-testid='search-job-card-company-name'], span.company")
                company = company_node.get_all_text(separator=" ", strip=True) if company_node else "JobLeads Executive Furniture"

                loc_node = _first(card, "[data-testid='search-job-card-location']")
                loc_text = loc_node.get_all_text(separator=" ", strip=True) if loc_node else "Italia"

                sal_node = _first(card, "[data-testid='job-card-chip-salary']")
                sal_text = sal_node.get_all_text(separator=" ", strip=True) if sal_node else None

                jk = f"jobleads_it_{hashlib.sha256((title + company + link).encode()).hexdigest()}"
                cat_code, role_norm = classify_italian_role(title)
                sw_tags = extract_software_tags(title)
                mach_tags = extract_machinery_tags(title)
                spons_assess = assess_sponsorship_evidence(f"{title} {sal_text or ''}", title, company)
                match_score, breakdown, priority = compute_candidate_match_score(
                    title, sal_text or "", company, loc_text, candidate_profile
                )

                job_data = {
                    "job_key": jk,
                    "title": title,
                    "original_title": title,
                    "company": company,
                    "location_text": loc_text,
                    "region": query_plan.region if query_plan.region != "All Italy (Nationwide)" else "Lombardia",
                    "country": "Italy",
                    "source": "JobLeads Italy",
                    "source_url": link,
                    "salary_text": sal_text,
                    "category_code": query_plan.category_code or cat_code,
                    "role_normalized": role_norm,
                    "software_tags": ", ".join(sw_tags) if sw_tags else None,
                    "machinery_tags": ", ".join(mach_tags) if mach_tags else None,
                    "sponsorship_status": spons_assess.status,
                    "sponsorship_confidence": spons_assess.confidence,
                    "sponsorship_reason": spons_assess.reason,
                    "candidate_match_score": match_score,
                    "match_score_breakdown": breakdown,
                    "priority_level": priority,
                    "posted_date": datetime.utcnow(),
                }

                stats["discovered"] += 1
                count += 1
                _, created = self.repo.upsert_job(job_data)
                if created:
                    stats["new"] += 1
                else:
                    stats["updated"] += 1

            report(f"[JobLeads Italy] Extracted {count} listings.")
        except Exception as e:
            report(f"[JobLeads Italy] Extraction failed: {e}")
            logger.warning("[JobLeads Italy] Extraction failed: %s", e)
            stats["errors"] += 1

    # --------------------------------------------------------------------------
    # Careerjet Italy Crawler
    # --------------------------------------------------------------------------
    def _crawl_careerjet_italy(
        self,
        query_plan: SearchQueryPlan,
        report: Callable[[str], None],
        stats: Dict[str, Any],
    ) -> None:
        loc = query_plan.region if query_plan.region != "All Italy (Nationwide)" else "Italia"
        url = f"https://www.careerjet.it/cerca/lavoro?s={quote_plus(query_plan.query_string)}&l={quote_plus(loc)}"
        report(f"[Careerjet Italy] Querying Italian manufacturing boards for '{query_plan.query_string}'...")

        try:
            res = Fetcher.get(url, timeout=15, follow_redirects=True)
            error = _response_error(res)
            if error:
                report(f"[Careerjet Italy] {error}")
                stats["errors"] += 1
                return

            stats["pages"] += 1
            candidate_profile = self.repo.get_or_create_candidate_profile()
            cards = res.css("article.job, div.job")
            count = 0
            for card in cards:
                title_node = _first(card, "h2 a, a.title")
                if not title_node:
                    continue

                title = title_node.get_all_text(separator=" ", strip=True)
                href = title_node.attrib.get("href", "")
                link = urljoin("https://www.careerjet.it", href) if href else url

                company_node = _first(card, "p.company, span.company, .company_name")
                company = company_node.get_all_text(separator=" ", strip=True) if company_node else "Azienda Settore Legno"

                loc_node = _first(card, "ul.location_list, p.locations_compact, .locations")
                loc_text = loc_node.get_all_text(separator=" ", strip=True) if loc_node else loc

                desc_node = _first(card, "div.desc, p.snippet")
                snippet = desc_node.get_all_text(separator=" ", strip=True) if desc_node else ""

                jk = f"careerjet_it_{hashlib.sha256((title + company + link).encode()).hexdigest()}"
                cat_code, role_norm = classify_italian_role(title)
                sw_tags = extract_software_tags(f"{title} {snippet}")
                mach_tags = extract_machinery_tags(f"{title} {snippet}")
                spons_assess = assess_sponsorship_evidence(f"{title} {snippet}", title, company)
                match_score, breakdown, priority = compute_candidate_match_score(
                    title, snippet, company, loc_text, candidate_profile
                )

                job_data = {
                    "job_key": jk,
                    "title": title,
                    "original_title": title,
                    "company": company,
                    "location_text": loc_text,
                    "region": query_plan.region if query_plan.region != "All Italy (Nationwide)" else "Veneto",
                    "country": "Italy",
                    "source": "Careerjet Italy",
                    "source_url": link,
                    "description_it": snippet,
                    "category_code": query_plan.category_code or cat_code,
                    "role_normalized": role_norm,
                    "software_tags": ", ".join(sw_tags) if sw_tags else None,
                    "machinery_tags": ", ".join(mach_tags) if mach_tags else None,
                    "sponsorship_status": spons_assess.status,
                    "sponsorship_confidence": spons_assess.confidence,
                    "sponsorship_reason": spons_assess.reason,
                    "candidate_match_score": match_score,
                    "match_score_breakdown": breakdown,
                    "priority_level": priority,
                    "posted_date": datetime.utcnow(),
                }

                stats["discovered"] += 1
                count += 1
                _, created = self.repo.upsert_job(job_data)
                if created:
                    stats["new"] += 1
                else:
                    stats["updated"] += 1

            report(f"[Careerjet Italy] Extracted {count} listings.")
        except Exception as e:
            report(f"[Careerjet Italy] Extraction error: {e}")
            logger.warning("[Careerjet Italy] Extraction error: %s", e)
            stats["errors"] += 1
