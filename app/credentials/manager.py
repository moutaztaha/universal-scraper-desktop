"""Secure credential storage and retrieval utilizing Windows Credential Manager (keyring) and .env fallback."""

from __future__ import annotations

import logging
import os
from typing import Optional
import keyring

logger = logging.getLogger(__name__)

SERVICE_PREFIX = "UniversalScraper"


class CredentialManager:
    """Manages credentials securely without storing secrets in code or git."""

    @classmethod
    def get_credential(cls, domain: str, username: Optional[str] = None) -> tuple[Optional[str], Optional[str]]:
        """Retrieve username and password for a domain.
        
        Order of precedence:
        1. Windows Credential Manager (keyring)
        2. Environment variables (.env)
        """
        service_name = f"{SERVICE_PREFIX}:{domain}"

        # 1. Check environment variables first if defined for target
        env_user = os.getenv("TARGET_USERNAME")
        env_pass = os.getenv("TARGET_PASSWORD")

        # If specific username requested or known from env
        target_user = username or env_user

        if target_user:
            try:
                stored_pass = keyring.get_password(service_name, target_user)
                if stored_pass:
                    return target_user, stored_pass
            except Exception as e:
                logger.debug("Failed to query keyring for %s: %s", domain, e)

        # Fallback to environment credentials if available
        if target_user and env_pass:
            return target_user, env_pass

        # If no user specified, try env user with env pass
        if env_user:
            return env_user, env_pass or None

        return None, None

    @classmethod
    def save_credential(cls, domain: str, username: str, password: str) -> bool:
        """Securely store password in Windows Credential Manager."""
        if not username or not password:
            return False
        service_name = f"{SERVICE_PREFIX}:{domain}"
        try:
            keyring.set_password(service_name, username, password)
            logger.info("Credentials securely stored in keyring for domain: %s (user: %s)", domain, username)
            return True
        except Exception as e:
            logger.error("Failed to store credentials in keyring: %s", e)
            return False

    @classmethod
    def delete_credential(cls, domain: str, username: str) -> bool:
        """Remove credential from Windows Credential Manager."""
        service_name = f"{SERVICE_PREFIX}:{domain}"
        try:
            keyring.delete_password(service_name, username)
            logger.info("Credentials deleted from keyring for domain: %s (user: %s)", domain, username)
            return True
        except Exception as e:
            logger.warning("Could not delete credential from keyring: %s", e)
            return False
