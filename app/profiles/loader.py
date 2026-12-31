"""Profile loading, discovery, serialization, and file management."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Dict, List, Optional
import yaml
from app.config import config
from app.profiles.schema import SiteProfile

logger = logging.getLogger(__name__)


class ProfileLoader:
    """Loads, saves, and manages website YAML profiles."""

    def __init__(self, profiles_dir: Optional[Path] = None):
        self.profiles_dir = profiles_dir or config.profiles_dir
        self.profiles_dir.mkdir(parents=True, exist_ok=True)
        self._profiles: Dict[str, SiteProfile] = {}

    def load_all_profiles(self) -> Dict[str, SiteProfile]:
        """Scan directory and load all valid profiles."""
        self._profiles.clear()
        search_dirs = [self.profiles_dir]

        # Also search user data dir profiles and default profiles dir if distinct
        user_profiles_dir = config.data_dir / "profiles"
        if user_profiles_dir not in search_dirs:
            search_dirs.append(user_profiles_dir)

        default_dir = config.profiles_dir
        if default_dir not in search_dirs:
            search_dirs.append(default_dir)

        for d in search_dirs:
            if not d.exists():
                continue
            for ext in ("*.yaml", "*.yml"):
                for file_path in d.rglob(ext):
                    try:
                        profile = self.load_profile_file(file_path)
                        if profile:
                            self._profiles[profile.name] = profile
                    except Exception as e:
                        logger.error("Failed to load profile %s: %s", file_path, e)

        logger.info("Loaded %d profiles from %s", len(self._profiles), [str(d) for d in search_dirs])
        return self._profiles

    def load_profile_file(self, path: Path) -> Optional[SiteProfile]:
        """Load and validate a single YAML profile."""
        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        if not data or not isinstance(data, dict):
            return None
        return SiteProfile.model_validate(data)

    def get_profile(self, name: str) -> Optional[SiteProfile]:
        if not self._profiles:
            self.load_all_profiles()
        if name in self._profiles:
            return self._profiles[name]
        name_lower = name.lower()
        for k, v in self._profiles.items():
            if k.lower() == name_lower or k.lower().startswith(name_lower):
                return v
        return None

    def find_by_domain(self, domain: str) -> Optional[SiteProfile]:
        """Find a matching profile by domain name."""
        if not self._profiles:
            self.load_all_profiles()

        domain_lower = domain.lower()
        for profile in self._profiles.values():
            for d in profile.domains:
                if d.lower() == domain_lower or domain_lower.endswith("." + d.lower()):
                    return profile
        return None

    def get_profile_for_domain(self, domain: str) -> Optional[SiteProfile]:
        """Alias for find_by_domain."""
        return self.find_by_domain(domain)

    def save_profile(self, profile: SiteProfile, filename: Optional[str] = None) -> Path:
        """Save a profile to YAML."""
        safe_name = filename or f"{profile.name.lower().replace(' ', '_')}.yaml"
        target_path = self.profiles_dir / "sites" / safe_name
        target_path.parent.mkdir(parents=True, exist_ok=True)

        data = profile.model_dump(mode="json", exclude_none=True)
        with open(target_path, "w", encoding="utf-8") as f:
            yaml.safe_dump(data, f, sort_keys=False, allow_unicode=True)

        self._profiles[profile.name] = profile
        logger.info("Saved profile %s to %s", profile.name, target_path)
        return target_path
