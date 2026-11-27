"""ProductPage Page Object covering catalog listing and product detail pages."""

from __future__ import annotations

from selenium.webdriver.common.by import By

from automation.pages.base_page import BasePage


class ProductPage(BasePage):
    """Interactions for product search results and product detail view."""

    CATALOG_SEARCH_INPUT = (By.ID, "catalog-search-input")
    CATALOG_SEARCH_BTN = (By.ID, "catalog-search-btn")
    RESULT_COUNT = (By.ID, "catalog-result-count")

    DETAIL_NAME = (By.ID, "detail-product-name")
    DETAIL_PRICE = (By.ID, "detail-product-price")
    DETAIL_QUANTITY = (By.ID, "detail-quantity")
    ADD_TO_CART_BTN = (By.ID, "add-to-cart-btn")
    CART_MESSAGE = (By.ID, "cart-message")
    GO_TO_CART_BTN = (By.ID, "go-to-cart-btn")

    def open_catalog(self) -> "ProductPage":
        self.open_path("/products")
        self.wait.until_visible(self.CATALOG_SEARCH_INPUT)
        return self

    def open_product_detail(self, product_id: int) -> "ProductPage":
        self.open_path(f"/products/{product_id}")
        self.wait.until_visible(self.DETAIL_NAME)
        return self

    def search_in_catalog(self, query: str) -> None:
        self.type_text(self.CATALOG_SEARCH_INPUT, query)
        self.click(self.CATALOG_SEARCH_BTN)
        self.wait.until_page_ready()

    def get_result_count(self) -> int:
        return int(self.get_text(self.RESULT_COUNT))

    def select_product_by_id(self, product_id: int) -> None:
        self.click((By.ID, f"view-product-{product_id}"))
        self.wait.until_url_contains(f"/products/{product_id}")
        self.wait.until_visible(self.DETAIL_NAME)

    def select_first_matching_product(self, product_name: str) -> None:
        locator = (
            By.XPATH,
            f"//a[contains(@class,'product-title') and contains(normalize-space(.), '{product_name}')]",
        )
        self.click(locator)
        self.wait.until_visible(self.DETAIL_NAME)

    def get_detail_title(self) -> str:
        return self.get_text(self.DETAIL_NAME)

    def get_detail_price_text(self) -> str:
        return self.get_text(self.DETAIL_PRICE)

    def add_to_cart(self, quantity: int = 1) -> str:
        self.type_text(self.DETAIL_QUANTITY, str(quantity))
        self.click(self.ADD_TO_CART_BTN)
        self.wait.until_non_empty_text(self.CART_MESSAGE)
        return self.get_text(self.CART_MESSAGE)

    def proceed_to_cart_from_detail(self) -> None:
        self.click(self.GO_TO_CART_BTN)
        self.wait.until_url_contains("/cart")
