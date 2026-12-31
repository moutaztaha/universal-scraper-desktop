"""Adapters package initialization."""

from app.adapters.base import SiteAdapter
from app.adapters.generic import GenericProfileAdapter
from app.adapters.detector import SiteDetector
from app.adapters.registry import AdapterRegistry

__all__ = [
    "SiteAdapter",
    "GenericProfileAdapter",
    "SiteDetector",
    "AdapterRegistry",
]
