"""Registry of adapters and factory functions."""

from __future__ import annotations

from typing import Dict, Optional
from urllib.parse import urlparse
from app.adapters.base import SiteAdapter
from app.adapters.generic import GenericProfileAdapter
from app.profiles.loader import ProfileLoader
from app.profiles.schema import SiteProfile


class AdapterRegistry:
    """Provides resolution from URLs and domains to appropriate SiteAdapter instances."""

    def __init__(self, profile_loader: Optional[ProfileLoader] = None):
        self.loader = profile_loader or ProfileLoader()
        self._custom_adapters: Dict[str, SiteAdapter] = {}

    def register_adapter(self, domain: str, adapter: SiteAdapter) -> None:
        self._custom_adapters[domain.lower()] = adapter

    def get_adapter_for_url(self, url: str) -> Optional[SiteAdapter]:
        parsed = urlparse(url)
        domain = parsed.netloc.lower()

        # Check explicit custom adapter
        for reg_domain, adapter in self._custom_adapters.items():
            if domain == reg_domain or domain.endswith("." + reg_domain):
                return adapter

        # Check profile by domain
        profile = self.loader.find_by_domain(domain)
        if profile:
            return GenericProfileAdapter(profile)

        # Fallback to generic forum profile if available
        generic_profile = self.loader.get_profile("Generic Forum")
        if generic_profile:
            return GenericProfileAdapter(generic_profile)

        return None

    def get_adapter_for_profile(self, profile: SiteProfile) -> SiteAdapter:
        return GenericProfileAdapter(profile)
