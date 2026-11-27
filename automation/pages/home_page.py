"""HomePage Page Object."""

from __future__ import annotations

from selenium.webdriver.common.by import By

from automation.pages.base_page import BasePage


class HomePage(BasePage):
    """Interactions for the PayFlow Demo Store landing page."""

    SEARCH_INPUT = (By.ID, "home-search-input")
    SEARCH_BUTTON = (By.ID, "home-search-btn")
    VIEW_ALL_BUTTON = (By.ID, "view-all-products-btn")
    FEATURED_GRID = (By.ID, "featured-products-grid")

    def open(self) -> "HomePage":
        self.open_path("/")
        self.wait.until_visible(self.SEARCH_INPUT)
        return self

    def search_product(self, query: str) -> None:
        self.type_text(self.SEARCH_INPUT, query)
        self.click(self.SEARCH_BUTTON)
        self.wait.until_url_contains("/products")

    def open_all_products(self) -> None:
        self.click(self.VIEW_ALL_BUTTON)
        self.wait.until_url_contains("/products")

    def quick_add_featured_product(self, product_id: int) -> None:
        self.click((By.ID, f"add-to-cart-{product_id}"))
        self.wait.until_condition(lambda d: int(self.get_text(self.NAV_CART_COUNT)) >= 1)
