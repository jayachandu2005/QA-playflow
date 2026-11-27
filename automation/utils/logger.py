"""Structured logging with automatic secret redaction."""

from __future__ import annotations

import logging
import re
from pathlib import Path

from config.settings import get_settings


class SecretMaskingFilter(logging.Filter):
    """Mask configured secrets and key patterns before log lines are emitted."""

    _KEY_PATTERN = re.compile(r"(rzp_(?:test|live)_[A-Za-z0-9]+)")

    def __init__(self, secrets: list[str]):
        super().__init__()
        self._secrets = [s for s in secrets if s]

    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage()
        for secret in self._secrets:
            if secret in msg:
                msg = msg.replace(secret, "***REDACTED***")
        msg = self._KEY_PATTERN.sub(lambda m: f"{m.group(1)[:9]}***", msg)
        record.msg = msg
        record.args = ()
        return True


def get_logger(name: str = "payflow.qa") -> logging.Logger:
    """Create or return a configured logger writing to console and reports/automation.log."""
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger

    settings = get_settings()
    settings.reports_dir.mkdir(parents=True, exist_ok=True)
    log_file: Path = settings.reports_dir / "automation.log"

    logger.setLevel(logging.INFO)
    logger.propagate = False

    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    mask_filter = SecretMaskingFilter(
        [
            settings.razorpay_key_secret,
            settings.flask_secret_key,
            settings.simulator_secret,
        ]
    )

    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setFormatter(formatter)
    file_handler.addFilter(mask_filter)

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)
    stream_handler.addFilter(mask_filter)

    logger.addHandler(file_handler)
    logger.addHandler(stream_handler)
    return logger
