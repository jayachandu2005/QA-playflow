
"""Base Page Object providing explicit-wait interactions and common navigation."""

from __future__ import annotations

import time

from selenium.common.exceptions import TimeoutException
from selenium.webdriver.common.by import By
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.support.ui import Select

from automation.utils.wait_utils import Locator, WaitUtils


class BasePage:
    """Shared base class for all PayFlow Page Objects."""

    NAV_CART_COUNT = (By.ID, "nav-cart-count")
    NAV_CART_LINK = (By.ID, "nav-cart-link")
    NAV_ORDERS_LINK = (By.ID, "nav-orders-link")
    NAV_PRODUCTS_LINK = (By.ID, "nav-products-link")
    GATEWAY_INDICATOR = (By.ID, "gateway-mode-indicator")

    def __init__(self, driver: WebDriver, base_url: str, timeout: int = 12):
        self.driver = driver
        self.base_url = base_url.rstrip("/")
        self.wait = WaitUtils(driver, timeout=timeout)

    def pause(self) -> None:
        """Pause briefly to make browser actions easier to observe."""
        time.sleep(1)

    def open_path(self, path: str = "/") -> None:
        target = (
            f"{self.base_url}{path}"
            if path.startswith("/")
            else f"{self.base_url}/{path}"
        )
        self.driver.get(target)
        self.wait.until_page_ready()
        self.pause()

    def click(self, locator: Locator) -> None:
        element = self.wait.until_clickable(locator)
        self.driver.execute_script(
            "arguments[0].scrollIntoView({block: 'center'});", element
        )
        element.click()
        self.pause()

    def type_text(
        self, locator: Locator, value: str, clear_first: bool = True
    ) -> None:
        element = self.wait.until_visible(locator)
        if clear_first:
            element.clear()
        element.send_keys(value)
        self.pause()

    def select_by_value(self, locator: Locator, value: str) -> None:
        element = self.wait.until_visible(locator)
        Select(element).select_by_value(value)
        self.pause()

    def get_text(self, locator: Locator) -> str:
        return self.wait.until_visible(locator).text.strip()

    def get_attribute(self, locator: Locator, attr: str) -> str:
        val = self.wait.until_present(locator).get_attribute(attr)
        return (val or "").strip()

    def is_visible(self, locator: Locator, timeout: int = 3) -> bool:
        try:
            self.wait.until_visible(locator, timeout=timeout)
            return True
        except TimeoutException:
            return False

    def get_nav_cart_count(self) -> int:
        return int(self.get_text(self.NAV_CART_COUNT))

    def go_to_cart(self) -> None:
        self.click(self.NAV_CART_LINK)
        self.wait.until_url_contains("/cart")

    def go_to_order_history(self) -> None:
        self.click(self.NAV_ORDERS_LINK)
        self.wait.until_url_contains("/orders")
