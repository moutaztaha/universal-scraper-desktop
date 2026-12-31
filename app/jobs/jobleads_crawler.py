"""JobLeads.com crawler adapter for executive and management furniture roles."""

from __future__ import annotations

import logging
import re
from typing import Any, Dict, List, Optional
from urllib.parse import quote

from scrapling import Selector
from app.jobs.country_registry import CountryInfo
from app.jobs.query_builder import (
    classify_role,
    extract_industry_tags,
    extract_software_tags,
    extract_visa_tags,
    get_cultural_role_query,
    parse_relative_posted_date,
)

logger = logging.getLogger(__name__)


def build_jobleads_url(
    country: CountryInfo,
    role: Optional[str] = None,
    industry: Optional[str] = None,
    software: Optional[str] = None,
    custom_query: Optional[str] = None,
    location: Optional[str] = None,
    visa_only: bool = False,
    page: int = 1,
) -> str:
    """Construct localized JobLeads search URL.

    Format: https://www.jobleads.com/{cc}/jobs/q/{query}/l/{location}
    """
    country_code = country.code.lower()
    query_parts = []

    if custom_query and custom_query.strip():
        query_parts.append(custom_query.strip())
    else:
        has_specific_role = bool(role and role not in ("All Management Roles", "All Roles", "Any Role"))
        has_specific_industry = bool(industry and industry not in ("All Furniture & Interiors", "All Industries", "Any Industry"))

        if has_specific_role:
            # Get culturally localized role
            role_q = get_cultural_role_query(role, country).replace('"', '')
            query_parts.append(role_q)

        if has_specific_industry:
            query_parts.append(industry.replace('"', ''))

        if not has_specific_role and not has_specific_industry:
            if country_code in ("de", "at", "ch"):
                query_parts.append("Möbel Produktion Fertigung")
            elif country_code in ("fr", "be"):
                query_parts.append("Meubles Production Agencement")
            elif country_code in ("es", "mx"):
                query_parts.append("Muebles Producción Fábrica")
            elif country_code == "it":
                query_parts.append("Mobili Produzione Falegnameria")
            else:
                query_parts.append("Furniture Factory Production")

        if software and software not in ("All Software", "Any Software"):
            clean_sw = software.replace("⭐", "").strip()
            query_parts.append(clean_sw)

        if visa_only:
            if country_code == "ca":
                query_parts.append("LMIA visa")
            elif country_code == "au":
                query_parts.append("visa sponsorship 482")
            elif country_code == "gb":
                query_parts.append("skilled worker visa")
            else:
                query_parts.append("visa sponsorship")

    query_str = " ".join(query_parts)
    encoded_q = quote(query_str)

    base = f"https://www.jobleads.com/{country_code}/jobs/q/{encoded_q}"
    if location and location.strip():
        encoded_l = quote(location.strip())
        base += f"/l/{encoded_l}"

    if page > 1:
        base += f"?p={page}"

    return base


def parse_jobleads_cards(selector: Selector, country: CountryInfo) -> List[Dict[str, Any]]:
    """Extract structured job records from a JobLeads.com HTML search page."""
    jobs: List[Dict[str, Any]] = []
    seen_keys = set()

    cards = selector.css('[data-testid="search-job-card"]')
    if not cards:
        # Fallback to direct job links
        cards = selector.css('a[data-testid="search-job-card-link"], a[href*="/job/"]')

    for card in cards:
        link_elem = card.css('a[data-testid="search-job-card-link"], a[href*="/job/"]')
        href = ""
        if link_elem:
            href = link_elem[0].attrib.get("href", "")
        elif card.tag == "a":
            href = card.attrib.get("href", "")

        if not href or "/job/" not in href:
            continue

        # Extract unique job key from URL
        # e.g. /gb/job/factory-project-manager--chelmsford--e86cba125b098d25a13bb45668cc2cf71
        key_match = re.search(r"--([a-f0-9]{20,})", href)
        if key_match:
            job_key = f"jobleads_{key_match.group(1)}"
        else:
            clean_href = href.split("?")[0].strip("/").replace("/", "_")
            job_key = f"jobleads_{clean_href}"

        if job_key in seen_keys:
            continue
        seen_keys.add(job_key)

        # Title
        title = ""
        title_elem = card.css('h2, [data-testid="search-job-card-link"]')
        if title_elem:
            title = title_elem[0].get_all_text(strip=True)
        if not title and link_elem:
            title = link_elem[0].get_all_text(strip=True)
        if not title:
            continue

        # Full URL
        full_url = href if href.startswith("http") else f"https://www.jobleads.com{href}"

        # Company
        company = "Confidential"
        comp_elem = card.css('[data-testid="search-job-card-company-name"]')
        if comp_elem:
            company = comp_elem[0].get_all_text(strip=True)
        elif card.css('[data-testid="search-job-card-company"]'):
            raw_comp = card.css('[data-testid="search-job-card-company"]')[0].get_all_text(strip=True)
            parts = [p.strip() for p in raw_comp.split("\n") if p.strip()]
            if parts:
                company = parts[0]

        # Location
        location = country.name
        loc_elem = card.css('[data-testid="search-job-card-company"]')
        if loc_elem:
            raw_loc = loc_elem[0].get_all_text(strip=True)
            # Typically formatted as Company \n Location or similar
            lines = [l.strip().lstrip("-• ") for l in raw_loc.split("\n") if l.strip()]
            if len(lines) > 1:
                location = lines[-1]
            elif lines and lines[0] != company:
                location = lines[0]

        # Salary
        salary_text = None
        sal_elem = card.css('[data-testid="job-card-chip-salary"]')
        if sal_elem:
            salary_text = sal_elem[0].get_all_text(strip=True)

        # Relative date
        posted_date_text = None
        date_elem = card.css('[data-testid="job-card-date"]')
        if date_elem:
            posted_date_text = date_elem[0].get_all_text(strip=True)

        parsed_posted_dt = parse_relative_posted_date(posted_date_text)

        # Description / Snippet
        desc = card.get_all_text(strip=True)

        # Auto-tagging
        role_category = classify_role(title, desc)
        industry_tags = extract_industry_tags(title, desc)
        software_tags = extract_software_tags(title, desc)
        is_sponsored, visa_tag_str = extract_visa_tags(title, desc)

        jobs.append({
            "job_key": job_key,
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
            "url": full_url,
            "source_domain": "jobleads.com",
            "description": desc or title,
            "status": "DISCOVERED",
            "posted_date_text": posted_date_text,
            "posted_date": parsed_posted_dt,
        })

    return jobs
