"""Logging configuration with secret redaction and rotating file handlers."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
import re
from pathlib import Path
from app.config import config

# Patterns to sanitize in logs
SENSITIVE_PATTERNS = [
    re.compile(r"(password|passwd|pwd|secret|token|api_key|auth|cookie|authorization)\s*[:=]\s*['\"]?([^'\"&\s,]+)", re.IGNORECASE),
    re.compile(r"(login_password|user_pass|pass)\s*=\s*([^&\s]+)", re.IGNORECASE),
]


class SecretSanitizingFilter(logging.Filter):
    """Logging filter that scrubs sensitive credentials from log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            msg = record.msg
            for pattern in SENSITIVE_PATTERNS:
                msg = pattern.sub(r"\1=********", msg)
            record.msg = msg

        if record.args:
            # Handle formatted message arguments
            sanitized_args = []
            if isinstance(record.args, dict):
                sanitized_dict = {}
                for k, v in record.args.items():
                    if isinstance(v, str):
                        val_str = v
                        for pattern in SENSITIVE_PATTERNS:
                            val_str = pattern.sub(r"\1=********", val_str)
                        sanitized_dict[k] = val_str
                    else:
                        sanitized_dict[k] = v
                record.args = sanitized_dict
            elif isinstance(record.args, tuple):
                for arg in record.args:
                    if isinstance(arg, str):
                        arg_str = arg
                        for pattern in SENSITIVE_PATTERNS:
                            arg_str = pattern.sub(r"\1=********", arg_str)
                        sanitized_args.append(arg_str)
                    else:
                        sanitized_args.append(arg)
                record.args = tuple(sanitized_args)

        return True


def setup_logging(logs_dir: Path | None = None, level: str = "INFO") -> None:
    """Setup application-wide rotating loggers."""
    target_dir = logs_dir or config.logs_dir
    target_dir.mkdir(parents=True, exist_ok=True)

    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, level.upper(), logging.INFO))

    # Clear existing handlers to avoid duplicate output
    root_logger.handlers.clear()

    formatter = logging.Formatter(
        "[%(asctime)s] [%(levelname)s] [%(name)s:%(lineno)d] - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    secret_filter = SecretSanitizingFilter()

    # 1. Console Handler
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    console_handler.addFilter(secret_filter)
    console_handler.setLevel(logging.INFO)
    root_logger.addHandler(console_handler)

    # 2. General App Log (Rotating 5MB x 5 backups)
    app_handler = RotatingFileHandler(
        target_dir / "app.log",
        maxBytes=5 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8",
    )
    app_handler.setFormatter(formatter)
    app_handler.addFilter(secret_filter)
    app_handler.setLevel(logging.DEBUG)
    root_logger.addHandler(app_handler)

    # 3. Crawler Dedicated Log
    crawler_logger = logging.getLogger("crawler")
    crawler_handler = RotatingFileHandler(
        target_dir / "crawler.log",
        maxBytes=10 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8",
    )
    crawler_handler.setFormatter(formatter)
    crawler_handler.addFilter(secret_filter)
    crawler_logger.addHandler(crawler_handler)

    # 4. Errors Dedicated Log
    errors_handler = RotatingFileHandler(
        target_dir / "errors.log",
        maxBytes=5 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8",
    )
    errors_handler.setFormatter(formatter)
    errors_handler.addFilter(secret_filter)
    errors_handler.setLevel(logging.ERROR)
    root_logger.addHandler(errors_handler)
