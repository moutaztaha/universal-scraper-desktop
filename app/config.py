"""Application configuration management for UniversalScraper."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional
import yaml
from pydantic import BaseModel, Field
from dotenv import load_dotenv

# Load any .env in workspace root
load_dotenv()


def get_default_data_dir() -> Path:
    """Determine the default data directory conforming to Rule 66.
    
    Precedence:
    1. DATA_DIR environment variable (if explicitly provided)
    2. %LOCALAPPDATA%\\UniversalScraper on Windows
    3. ~/.universalscraper on Linux/macOS
    """
    env_data_dir = os.getenv("DATA_DIR")
    if env_data_dir:
        path = Path(env_data_dir).resolve()
        path.mkdir(parents=True, exist_ok=True)
        return path

    local_app_data = os.getenv("LOCALAPPDATA")
    if local_app_data:
        path = Path(local_app_data) / "UniversalScraper"
    else:
        path = Path.home() / ".universalscraper"

    try:
        path.mkdir(parents=True, exist_ok=True)
        return path
    except Exception:
        # Fallback to local data folder if appdata is inaccessible
        fallback = Path("data").resolve()
        fallback.mkdir(parents=True, exist_ok=True)
        return fallback


def get_default_profiles_dir() -> Path:
    """Resolve profiles directory across development and frozen PyInstaller packages."""
    import sys
    # 1. PyInstaller temporary directory
    if hasattr(sys, "_MEIPASS"):
        meipass_dir = Path(sys._MEIPASS) / "profiles"
        if meipass_dir.exists():
            return meipass_dir

    # 2. Alongside executable in one-dir mode
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).parent
        if (exe_dir / "_internal" / "profiles").exists():
            return exe_dir / "_internal" / "profiles"
        if (exe_dir / "profiles").exists():
            return exe_dir / "profiles"

    # 3. Source repository root
    repo_profiles = Path(__file__).resolve().parent.parent / "profiles"
    if repo_profiles.exists():
        return repo_profiles

    # 4. Fallback to cwd
    return Path("profiles").resolve()


class AppConfig(BaseModel):
    """Global configuration settings for UniversalScraper."""

    # Paths
    data_dir: Path = Field(default_factory=get_default_data_dir)
    profiles_dir: Path = Field(default_factory=get_default_profiles_dir)
    
    # Crawler Defaults
    request_timeout: float = Field(default=30.0, description="HTTP request timeout in seconds")
    request_delay: float = Field(default=1.0, description="Polite delay between consecutive requests")
    max_concurrency: int = Field(default=2, description="Maximum concurrent network requests")
    max_retries: int = Field(default=3, description="Retry count for transient network errors")
    backoff_factor: float = Field(default=1.5, description="Exponential backoff factor")
    
    # Storage & Features
    download_images: bool = Field(default=True, description="Download topic images locally")
    save_html_snapshots: bool = Field(default=False, description="Save HTML response snapshots")
    respect_robots_txt: bool = Field(default=True, description="Respect robots.txt by default")
    generate_thumbnails: bool = Field(default=True, description="Generate thumbnails for gallery speed")
    thumbnail_size: tuple[int, int] = (250, 250)
    
    # Proxies & Browser Bridge
    http_proxy: Optional[str] = Field(default_factory=lambda: os.getenv("HTTP_PROXY") or None)
    https_proxy: Optional[str] = Field(default_factory=lambda: os.getenv("HTTPS_PROXY") or None)
    use_brave_browser: bool = Field(default=True, description="Route requests via Brave Browser CDP (with active extensions)")
    brave_cdp_port: int = Field(default=9222, description="Brave remote debugging CDP port")

    # Logging
    log_level: str = "INFO"

    @property
    def config_file_path(self) -> Path:
        return self.data_dir / "config.yaml"

    @property
    def database_path(self) -> Path:
        db_dir = self.data_dir / "database"
        db_dir.mkdir(parents=True, exist_ok=True)
        return db_dir / "universal_scraper.db"

    @property
    def database_url(self) -> str:
        return f"sqlite:///{self.database_path.as_posix()}"

    @property
    def images_dir(self) -> Path:
        path = self.data_dir / "images"
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def thumbnails_dir(self) -> Path:
        path = self.data_dir / "thumbnails"
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def snapshots_dir(self) -> Path:
        path = self.data_dir / "snapshots"
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def exports_dir(self) -> Path:
        path = self.data_dir / "exports"
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def logs_dir(self) -> Path:
        path = self.data_dir / "logs"
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def crawl_state_dir(self) -> Path:
        path = self.data_dir / "crawl_state"
        path.mkdir(parents=True, exist_ok=True)
        return path

    def save_to_yaml(self) -> None:
        """Persist current settings to config.yaml."""
        data = {
            "request_timeout": self.request_timeout,
            "request_delay": self.request_delay,
            "max_concurrency": self.max_concurrency,
            "max_retries": self.max_retries,
            "download_images": self.download_images,
            "save_html_snapshots": self.save_html_snapshots,
            "respect_robots_txt": self.respect_robots_txt,
            "http_proxy": self.http_proxy,
            "https_proxy": self.https_proxy,
            "use_brave_browser": self.use_brave_browser,
            "brave_cdp_port": self.brave_cdp_port,
            "log_level": self.log_level,
        }
        with open(self.config_file_path, "w", encoding="utf-8") as f:
            yaml.safe_dump(data, f, sort_keys=False)

    def load_from_yaml(self) -> None:
        """Load persistent settings from config.yaml if present."""
        if not self.config_file_path.exists():
            return
        try:
            with open(self.config_file_path, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f)
            if data and isinstance(data, dict):
                for k, v in data.items():
                    if hasattr(self, k):
                        setattr(self, k, v)
        except Exception:
            pass


# Global singleton instance
config = AppConfig()
config.load_from_yaml()
