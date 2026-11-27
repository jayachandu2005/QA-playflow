"""Centralized environment and runtime configuration for PayFlow QA."""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env", override=False)


def _as_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def mask_secret(secret: str | None) -> str:
    """Return a masked representation of sensitive credentials for safe logging."""
    if not secret:
        return "<unset>"
    if len(secret) <= 6:
        return "***"
    return f"{secret[:4]}***{secret[-2:]}"


@dataclass(frozen=True)
class Settings:
    """Application and automation settings loaded from environment variables."""

    base_dir: Path
    app_host: str
    app_port: int
    base_url: str
    flask_secret_key: str
    database_path: Path
    enable_test_endpoints: bool

    payment_provider: str
    razorpay_key_id: str
    razorpay_key_secret: str
    simulator_secret: str

    headless: bool
    explicit_wait_seconds: int
    page_load_timeout_seconds: int
    record_video: str

    reports_dir: Path
    screenshots_dir: Path
    recordings_dir: Path

    @property
    def has_valid_razorpay_test_credentials(self) -> bool:
        """True only when non-empty Razorpay TEST credentials (rzp_test_*) are configured."""
        return (
            bool(self.razorpay_key_id)
            and bool(self.razorpay_key_secret)
            and self.razorpay_key_id.startswith("rzp_test_")
        )

    @property
    def active_gateway(self) -> str:
        """Resolve which payment provider is active ('razorpay' or 'simulator')."""
        if self.razorpay_key_id.startswith("rzp_live_"):
            raise ValueError(
                "Live Razorpay credentials (rzp_live_*) are strictly forbidden in QA automation."
            )
        mode = (self.payment_provider or "auto").strip().lower()
        if mode == "razorpay":
            if not self.has_valid_razorpay_test_credentials:
                raise ValueError(
                    "PAYMENT_PROVIDER=razorpay requires valid rzp_test_* RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET."
                )
            return "razorpay"
        if mode == "simulator":
            return "simulator"
        return "razorpay" if self.has_valid_razorpay_test_credentials else "simulator"

    def resolve_database_path(self) -> Path:
        """Return absolute path to the SQLite database file."""
        if self.database_path.is_absolute():
            return self.database_path
        return self.base_dir / self.database_path


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Load and cache runtime settings from environment variables."""
    app_host = os.getenv("APP_HOST", "127.0.0.1").strip()
    app_port = int(os.getenv("APP_PORT", "5000"))
    base_url = os.getenv("BASE_URL", f"http://{app_host}:{app_port}").rstrip("/")

    db_raw = os.getenv("DATABASE_PATH", "demo_store/payflow.db").strip()

    return Settings(
        base_dir=BASE_DIR,
        app_host=app_host,
        app_port=app_port,
        base_url=base_url,
        flask_secret_key=os.getenv("FLASK_SECRET_KEY", "payflow-qa-local-dev-session-key"),
        database_path=Path(db_raw),
        enable_test_endpoints=_as_bool(os.getenv("ENABLE_TEST_ENDPOINTS"), default=True),
        payment_provider=os.getenv("PAYMENT_PROVIDER", "auto").strip().lower(),
        razorpay_key_id=os.getenv("RAZORPAY_KEY_ID", "").strip(),
        razorpay_key_secret=os.getenv("RAZORPAY_KEY_SECRET", "").strip(),
        simulator_secret=os.getenv("SIMULATOR_SECRET", "payflow-local-simulator-secret").strip(),
        headless=_as_bool(os.getenv("HEADLESS"), default=True),
        explicit_wait_seconds=int(os.getenv("EXPLICIT_WAIT_SECONDS", "12")),
        page_load_timeout_seconds=int(os.getenv("PAGE_LOAD_TIMEOUT_SECONDS", "30")),
        record_video=os.getenv("RECORD_VIDEO", "auto").strip().lower(),
        reports_dir=BASE_DIR / "reports",
        screenshots_dir=BASE_DIR / "screenshots",
        recordings_dir=BASE_DIR / "recordings",
    )
