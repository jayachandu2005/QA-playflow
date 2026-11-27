"""Pytest fixtures, CLI options, server lifecycle, and reporting hooks for PayFlow QA."""

from __future__ import annotations

import base64
import os
import socket
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Generator

import pytest
import requests
from selenium.webdriver.remote.webdriver import WebDriver
from werkzeug.serving import make_server

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from automation.utils.api_client import StoreApiClient
from automation.utils.driver_factory import create_webdriver
from automation.utils.logger import get_logger
from automation.utils.screenshot_utils import capture_screenshot
from automation.utils.video_recorder import BrowserVideoRecorder
from config.settings import Settings, get_settings
from demo_store.app import create_app


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--headed",
        action="store_true",
        default=False,
        help="Run Chrome in visible (headed) mode instead of headless mode.",
    )
    parser.addoption(
        "--base-url",
        action="store",
        default=None,
        help="Override target Demo Store base URL (default from .env / settings).",
    )
    parser.addoption(
        "--record-video",
        action="store",
        choices=["auto", "always", "never"],
        default="auto",
        help="Video recording mode: auto (headed only), always, or never.",
    )


def pytest_configure(config: pytest.Config) -> None:
    settings = get_settings()
    settings.reports_dir.mkdir(parents=True, exist_ok=True)
    settings.screenshots_dir.mkdir(parents=True, exist_ok=True)
    settings.recordings_dir.mkdir(parents=True, exist_ok=True)


def pytest_html_report_title(report) -> None:
    report.title = "PayFlow QA — End-to-End Payment Automation Report"


def _is_server_up(base_url: str) -> bool:
    try:
        resp = requests.get(f"{base_url}/api/health", timeout=1.5)
        return resp.status_code == 200
    except Exception:
        return False


@pytest.fixture(scope="session")
def settings(pytestconfig: pytest.Config) -> Settings:
    cfg = get_settings()
    cli_base = pytestconfig.getoption("--base-url")
    if cli_base:
        os.environ["BASE_URL"] = cli_base
    return cfg


def _pick_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.fixture(scope="session")
def live_server(pytestconfig: pytest.Config, settings: Settings) -> Generator[str, None, None]:
    """Start an isolated Flask server for the test session unless --base-url targets an active server."""
    logger = get_logger("payflow.server")
    cli_url = pytestconfig.getoption("--base-url")
    if cli_url:
        target_url = cli_url.rstrip("/")
        if _is_server_up(target_url):
            logger.info("Using user-specified Demo Store at %s", target_url)
            yield target_url
            return
        raise RuntimeError(f"Requested --base-url {target_url} is not reachable.")

    host = settings.app_host
    port = settings.app_port if not _is_server_up(settings.base_url) else _pick_free_port()
    target_url = f"http://{host}:{port}"

    app = create_app(settings)
    server = make_server(host, port, app, threaded=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    deadline = time.monotonic() + 10.0
    while time.monotonic() < deadline:
        if _is_server_up(target_url):
            break
        time.sleep(0.1)
    else:
        server.shutdown()
        raise RuntimeError(f"Demo Store failed to start on {target_url}")

    logger.info("Started embedded Demo Store server at %s (gateway=%s)", target_url, settings.active_gateway)
    try:
        yield target_url
    finally:
        server.shutdown()
        logger.info("Stopped embedded Demo Store server.")


@pytest.fixture(scope="session")
def base_url(live_server: str) -> str:
    return live_server


@pytest.fixture(scope="session")
def api_client(live_server: str, settings: Settings) -> StoreApiClient:
    client = StoreApiClient(live_server, settings.resolve_database_path())
    client.reset_test_data()
    return client


@pytest.fixture(scope="session")
def is_headed(pytestconfig: pytest.Config, settings: Settings) -> bool:
    if pytestconfig.getoption("--headed"):
        return True
    return not settings.headless


@pytest.fixture(scope="function")
def evidence(request: pytest.FixtureRequest) -> dict[str, str]:
    """Per-test dictionary where tests can record order/payment references for reports."""
    data: dict[str, str] = {}
    request.node._payflow_evidence = data  # type: ignore[attr-defined]
    return data



@pytest.fixture(scope="function")
def driver(
    request: pytest.FixtureRequest,
    pytestconfig: pytest.Config,
    settings: Settings,
    is_headed: bool,
    live_server: str,
) -> Generator[WebDriver, None, None]:
    """Initialize a fresh Chrome WebDriver per test with logging, screenshot, and video support."""
    logger = get_logger("payflow.test")
    test_name = request.node.name
    start_dt = datetime.now(timezone.utc)

    logger.info(
        "START %s | mode=%s | url=%s",
        test_name,
        "HEADED" if is_headed else "HEADLESS",
        live_server,
    )

    web_driver = create_webdriver(settings, headed=is_headed)

    record_opt = pytestconfig.getoption("--record-video")
    should_record = (
        record_opt == "always"
        or (record_opt == "auto" and is_headed)
    )

    recorder: BrowserVideoRecorder | None = None

    if should_record:
        recorder = BrowserVideoRecorder(
            web_driver,
            settings.recordings_dir,
            test_name,
            fps=4,
        )
        recorder.start()

    request.node._payflow_driver = web_driver  # type: ignore[attr-defined]

    try:
        yield web_driver
    finally:
        video_path: Path | None = None

        if recorder is not None:
            video_path = recorder.stop_and_save()

            if video_path:
                logger.info("VIDEO %s -> %s", test_name, video_path)
                request.node._payflow_video = str(video_path)  # type: ignore[attr-defined]

        end_dt = datetime.now(timezone.utc)
        elapsed = (end_dt - start_dt).total_seconds()

        logger.info("END   %s | duration=%.2fs", test_name, elapsed)

        web_driver.quit()


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo):
    """Capture screenshots on test failure and attach evidence to pytest-html reports."""
    outcome = yield
    report = outcome.get_result()
    logger = get_logger("payflow.report")

    if report.when not in {"setup", "call"}:
        return

    extras = list(getattr(report, "extras", []))
    pytest_html = item.config.pluginmanager.getplugin("html")

    web_driver: WebDriver | None = getattr(item, "_payflow_driver", None)
    if report.failed and web_driver is not None:
        settings = get_settings()
        shot_path = capture_screenshot(web_driver, settings.screenshots_dir, f"FAIL_{item.name}")
        if shot_path:
            logger.error("FAILURE SCREENSHOT %s -> %s", item.name, shot_path)
            if pytest_html is not None:
                encoded = base64.b64encode(shot_path.read_bytes()).decode("ascii")
                extras.append(pytest_html.extras.png(encoded, name=f"Failure Screenshot ({shot_path.name})"))

    if report.when == "call" and pytest_html is not None:
        ev: dict[str, str] = getattr(item, "_payflow_evidence", {})
        if ev:
            summary_html = "<br>".join(f"<b>{k}:</b> {v}" for k, v in ev.items())
            extras.append(pytest_html.extras.html(f"<div>{summary_html}</div>"))
        video_path = getattr(item, "_payflow_video", None)
        if video_path:
            extras.append(pytest_html.extras.url(video_path, name="Execution Video (.avi)"))

    report.extras = extras
