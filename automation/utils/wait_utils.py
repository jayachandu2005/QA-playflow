"""Explicit wait helpers for deterministic Selenium 4 interactions."""

from __future__ import annotations

from typing import Callable, TypeVar

from selenium.common.exceptions import StaleElementReferenceException
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.remote.webelement import WebElement
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

T = TypeVar("T")
Locator = tuple[str, str]


class WaitUtils:
    """Reusable explicit wait wrappers (no arbitrary time.sleep calls)."""

    def __init__(self, driver: WebDriver, timeout: int = 12):
        self.driver = driver
        self.timeout = timeout

    def _wait(self, timeout: int | None = None) -> WebDriverWait:
        return WebDriverWait(
            self.driver,
            timeout if timeout is not None else self.timeout,
            ignored_exceptions=(StaleElementReferenceException,),
        )

    def until_visible(self, locator: Locator, timeout: int | None = None) -> WebElement:
        return self._wait(timeout).until(EC.visibility_of_element_located(locator))

    def until_all_visible(self, locator: Locator, timeout: int | None = None) -> list[WebElement]:
        return self._wait(timeout).until(EC.visibility_of_all_elements_located(locator))

    def until_present(self, locator: Locator, timeout: int | None = None) -> WebElement:
        return self._wait(timeout).until(EC.presence_of_element_located(locator))

    def until_clickable(self, locator: Locator, timeout: int | None = None) -> WebElement:
        return self._wait(timeout).until(EC.element_to_be_clickable(locator))

    def until_text_present(self, locator: Locator, text: str, timeout: int | None = None) -> bool:
        return bool(self._wait(timeout).until(EC.text_to_be_present_in_element(locator, text)))

    def until_non_empty_text(self, locator: Locator, timeout: int | None = None) -> WebElement:
        def _has_text(drv: WebDriver) -> WebElement | bool:
            el = drv.find_element(*locator)
            return el if el.is_displayed() and el.text.strip() else False

        return self._wait(timeout).until(_has_text)  # type: ignore[return-value]

    def until_url_contains(self, fragment: str, timeout: int | None = None) -> bool:
        return bool(self._wait(timeout).until(EC.url_contains(fragment)))

    def until_page_ready(self, timeout: int | None = None) -> bool:
        return bool(
            self._wait(timeout).until(
                lambda drv: drv.execute_script("return document.readyState") == "complete"
            )
        )

    def until_condition(self, predicate: Callable[[WebDriver], T], timeout: int | None = None) -> T:
        return self._wait(timeout).until(predicate)
