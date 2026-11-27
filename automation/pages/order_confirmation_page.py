"""OrderConfirmationPage Page Object covering success, failure, and order history."""

from __future__ import annotations

from selenium.webdriver.common.by import By

from automation.pages.base_page import BasePage


class OrderConfirmationPage(BasePage):
    """Verifies order success, order failure/pending/cancelled, and order history pages."""

    SUCCESS_HEADING = (By.ID, "success-heading")
    FAILURE_HEADING = (By.ID, "failure-heading")
    FAILURE_REASON = (By.ID, "failure-reason")
    ORDER_REF = (By.ID, "order-ref")
    TRANSACTION_REF = (By.ID, "transaction-ref")
    PAYMENT_STATUS = (By.ID, "payment-status")
    ORDER_STATUS = (By.ID, "order-status")
    ORDER_TOTAL = (By.ID, "order-total")
    RETRY_PAYMENT_BTN = (By.ID, "retry-payment-btn")
    VIEW_HISTORY_BTN = (By.ID, "view-order-history-btn")

    # Order history locators
    HISTORY_SEARCH_INPUT = (By.ID, "order-search-input")
    HISTORY_SEARCH_BTN = (By.ID, "order-search-btn")
    HISTORY_STATUS_FILTER = (By.ID, "order-status-filter")

    def is_success_page(self) -> bool:
        return "/order/success/" in self.driver.current_url and self.is_visible(self.SUCCESS_HEADING, timeout=5)

    def is_failure_page(self) -> bool:
        return "/order/failure/" in self.driver.current_url and self.is_visible(self.FAILURE_HEADING, timeout=5)

    def get_success_heading(self) -> str:
        return self.get_text(self.SUCCESS_HEADING)

    def get_failure_heading(self) -> str:
        return self.get_text(self.FAILURE_HEADING)

    def get_failure_reason(self) -> str:
        return self.get_text(self.FAILURE_REASON)

    def get_order_ref(self) -> str:
        return self.get_text(self.ORDER_REF)

    def get_transaction_ref(self) -> str:
        return self.get_text(self.TRANSACTION_REF)

    def get_payment_status(self) -> str:
        return self.get_text(self.PAYMENT_STATUS)

    def get_order_status(self) -> str:
        return self.get_text(self.ORDER_STATUS)

    def get_order_total_text(self) -> str:
        return self.get_text(self.ORDER_TOTAL)

    def open_history(self) -> "OrderConfirmationPage":
        self.open_path("/orders")
        self.wait.until_visible(self.HISTORY_SEARCH_INPUT)
        return self

    def search_order_history(self, query: str, status: str = "ALL") -> None:
        self.type_text(self.HISTORY_SEARCH_INPUT, query)
        self.select_by_value(self.HISTORY_STATUS_FILTER, status)
        self.click(self.HISTORY_SEARCH_BTN)
        self.wait.until_page_ready()

    def is_order_in_history(self, order_ref: str) -> bool:
        return self.is_visible((By.ID, f"order-row-{order_ref}"), timeout=5)

    def get_history_status(self, order_ref: str) -> str:
        return self.get_text((By.ID, f"history-status-{order_ref}"))

    def get_history_transaction_ref(self, order_ref: str) -> str:
        return self.get_text((By.ID, f"history-tx-{order_ref}"))
