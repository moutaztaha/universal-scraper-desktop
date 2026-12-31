"""Pydantic schemas for website profiles, selector rules, and options."""

from __future__ import annotations

from typing import List, Optional, Union
from pydantic import BaseModel, Field


class SelectorRule(BaseModel):
    """Represents a single or fallback selector with extraction rules."""
    css: Optional[Union[str, List[str]]] = None
    xpath: Optional[Union[str, List[str]]] = None
    attribute: Optional[str] = None  # e.g., "href", "src", "data-src", or None for text
    regex: Optional[str] = None      # Optional regex pattern to extract captured group
    fallback_value: Optional[str] = None


class AuthConfig(BaseModel):
    """Authentication configuration for the site."""
    required: bool = False
    method: str = "none"  # "none", "form", "cookie"
    login_url: Optional[str] = None
    username_field: Optional[str] = "login_username"
    password_field: Optional[str] = "login_password"
    extra_form_fields: dict[str, str] = Field(default_factory=dict)
    success_indicator: Optional[str] = None  # CSS or text indicating logged-in state


class ListingConfig(BaseModel):
    """Extraction selectors for the forum/listing page."""
    topic_link_selector: SelectorRule
    next_page_selector: Optional[SelectorRule] = None
    pagination_links_selector: Optional[SelectorRule] = None
    page_url_pattern: Optional[str] = None  # Optional regex or format pattern
    topic_row_selector: Optional[str] = None  # Optional container per topic
    listing_size_selector: Optional[SelectorRule] = None  # If size is visible on listing


class TopicConfig(BaseModel):
    """Extraction selectors for individual topic/detail pages."""
    title_selector: SelectorRule
    torrent_size_selector: Optional[SelectorRule] = None
    image_selector: Optional[SelectorRule] = None
    author_selector: Optional[SelectorRule] = None
    date_selector: Optional[SelectorRule] = None
    category_selector: Optional[SelectorRule] = None
    content_selector: Optional[SelectorRule] = None


class ProfileVersionEntry(BaseModel):
    """Represents a historical change entry for a profile."""
    version: str
    date: Optional[str] = None
    changes: Optional[str] = None
    author: Optional[str] = None


class ProfileOptions(BaseModel):
    """Crawl behavior, throttling, and concurrency options for the site."""
    download_images: bool = True
    max_images_per_topic: Optional[int] = None  # None for unlimited
    max_concurrency: int = 3
    save_html_snapshot: bool = False
    request_delay: float = 1.0
    browser_mode: str = "http"  # "http", "dynamic", "stealth"
    respect_robots_txt: bool = True
    user_agent: Optional[str] = "UniversalScraper"


class SiteProfile(BaseModel):
    """Top-level profile specification for a website with version history."""
    name: str
    version: str = "1.0.0"
    created_at: Optional[str] = None
    updated_at: Optional[str] = None
    version_history: List[ProfileVersionEntry] = Field(default_factory=list)
    domains: List[str] = Field(default_factory=list)
    site_type: str = "forum"  # forum, blog, store, listing
    description: Optional[str] = None
    
    authentication: AuthConfig = Field(default_factory=AuthConfig)
    listing: ListingConfig
    topic: TopicConfig
    options: ProfileOptions = Field(default_factory=ProfileOptions)
