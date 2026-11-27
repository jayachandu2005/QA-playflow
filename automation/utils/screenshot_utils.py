"""Screenshot capture helper for failure diagnostics and step evidence."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path

from selenium.webdriver.remote.webdriver import WebDriver


def _sanitize_name(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", name).strip("_")


def capture_screenshot(driver: WebDriver, screenshots_dir: Path, label: str) -> Path | None:
    """Save a PNG screenshot and return its path, or None if the browser is unavailable."""
    screenshots_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")[:-3]
    filename = f"{_sanitize_name(label)}_{timestamp}.png"
    target = screenshots_dir / filename
    try:
        if driver.save_screenshot(str(target)):
            return target
    except Exception:
        return None
    return None
