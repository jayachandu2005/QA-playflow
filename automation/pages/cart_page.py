"""CartPage Page Object."""

from __future__ import annotations

from selenium.webdriver.common.by import By

from automation.pages.base_page import BasePage


class CartPage(BasePage):
    """Interactions for shopping cart verification, quantity updates, and removal."""

    CART_TABLE = (By.ID, "cart-table")
    SUBTOTAL = (By.ID, "cart-subtotal")
    SHIPPING = (By.ID, "cart-shipping")
    TOTAL = (By.ID, "cart-total")
    PROCEED_TO_CHECKOUT_BTN = (By.ID, "proceed-to-checkout-btn")
    EMPTY_CART_MSG = (By.ID, "empty-cart-message")

    def open(self) -> "CartPage":
        self.open_path("/cart")
        return self

    def has_item(self, product_id: int) -> bool:
        return self.is_visible((By.ID, f"cart-item-{product_id}"), timeout=4)

    def get_item_quantity(self, product_id: int) -> int:
        return int(self.get_attribute((By.ID, f"cart-qty-{product_id}"), "value"))

    def update_item_quantity(self, product_id: int, quantity: int) -> None:
        self.type_text((By.ID, f"cart-qty-{product_id}"), str(quantity))
        self.click((By.ID, f"update-qty-btn-{product_id}"))
        self.wait.until_page_ready()
        if quantity > 0:
            self.wait.until_condition(
                lambda d: int(d.find_element(By.ID, f"cart-qty-{product_id}").get_attribute("value") or 0)
                == quantity
            )

    def remove_item(self, product_id: int) -> None:
        self.click((By.ID, f"remove-item-btn-{product_id}"))
        self.wait.until_page_ready()

    def get_line_total_text(self, product_id: int) -> str:
        return self.get_text((By.ID, f"line-total-{product_id}"))

    def get_subtotal_text(self) -> str:
        return self.get_text(self.SUBTOTAL)

    def get_shipping_text(self) -> str:
        return self.get_text(self.SHIPPING)

    def get_total_text(self) -> str:
        return self.get_text(self.TOTAL)

    def get_total_paise(self) -> int:
        return int(self.get_attribute(self.TOTAL, "data-paise"))

    def is_empty(self) -> bool:
        return self.is_visible(self.EMPTY_CART_MSG, timeout=4)

    def proceed_to_checkout(self) -> None:
        self.click(self.PROCEED_TO_CHECKOUT_BTN)
        self.wait.until_url_contains("/checkout")
