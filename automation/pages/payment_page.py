"""PaymentPage Page Object covering the store payment screen and simulated gateway checkout."""

from __future__ import annotations

from selenium.webdriver.common.by import By

from automation.pages.base_page import BasePage
from automation.utils.test_data import CardData


class PaymentPage(BasePage):
    """Interactions for initiating payment and completing simulated gateway checkout details."""

    # Store /payment/<order_ref> locators
    ORDER_REF = (By.ID, "payment-order-ref")
    GATEWAY_BADGE = (By.ID, "payment-gateway-badge")
    PAYMENT_STATUS_BADGE = (By.ID, "payment-status-badge")
    ORDER_TOTAL = (By.ID, "payment-order-total")
    START_PAYMENT_BTN = (By.ID, "start-payment-btn")
    CANCEL_PAYMENT_BTN = (By.ID, "cancel-order-payment-btn")
    DUPLICATE_ALERT = (By.ID, "duplicate-payment-alert")
    PAYMENT_ERROR_BOX = (By.ID, "payment-error-box")

    # Simulated Gateway /gateway/checkout/<attempt_id> locators
    SIM_BANNER = (By.ID, "simulator-banner")
    GW_METHOD_SELECT = (By.ID, "gw-method-select")
    SIM_CARD_NUMBER = (By.ID, "sim-card-number")
    SIM_CARD_EXPIRY = (By.ID, "sim-card-expiry")
    SIM_CARD_CVV = (By.ID, "sim-card-cvv")
    SIM_CARD_NAME = (By.ID, "sim-card-name")
    SIM_UPI_ID = (By.ID, "sim-upi-id")
    SIM_SCENARIO = (By.ID, "sim-scenario")
    GW_PAY_BTN = (By.ID, "gw-pay-btn")
    GW_CANCEL_BTN = (By.ID, "gw-cancel-btn")

    def open_for_order(self, order_ref: str) -> "PaymentPage":
        self.open_path(f"/payment/{order_ref}")
        self.wait.until_visible(self.ORDER_REF)
        return self

    def get_order_ref(self) -> str:
        return self.get_text(self.ORDER_REF)

    def get_gateway_mode_label(self) -> str:
        return self.get_text(self.GATEWAY_BADGE)

    def is_duplicate_payment_blocked(self) -> bool:
        return self.is_visible(self.DUPLICATE_ALERT, timeout=4)

    def is_start_button_enabled(self) -> bool:
        return self.wait.until_present(self.START_PAYMENT_BTN).is_enabled()

    def proceed_to_gateway(self) -> None:
        self.click(self.START_PAYMENT_BTN)
        self.wait.until_url_contains("/gateway/checkout/")
        self.wait.until_visible(self.SIM_BANNER)

    def cancel_from_payment_page(self) -> None:
        self.click(self.CANCEL_PAYMENT_BTN)
        self.wait.until_url_contains("/order/failure/")

    def enter_card_and_continue(self, card: CardData, scenario: str = "auto") -> None:
        self.select_by_value(self.GW_METHOD_SELECT, "card")
        self.type_text(self.SIM_CARD_NUMBER, card.number)
        self.type_text(self.SIM_CARD_EXPIRY, card.expiry)
        self.type_text(self.SIM_CARD_CVV, card.cvv)
        self.type_text(self.SIM_CARD_NAME, card.holder_name)
        self.select_by_value(self.SIM_SCENARIO, scenario)
        self.click(self.GW_PAY_BTN)
        self.wait.until_url_contains("/gateway/otp/")

    def enter_upi_and_continue(self, upi_id: str, scenario: str = "auto") -> None:
        self.select_by_value(self.GW_METHOD_SELECT, "upi")
        self.type_text(self.SIM_UPI_ID, upi_id)
        self.select_by_value(self.SIM_SCENARIO, scenario)
        self.click(self.GW_PAY_BTN)
        self.wait.until_url_contains("/gateway/otp/")

    def cancel_at_gateway(self) -> None:
        self.click(self.GW_CANCEL_BTN)
        self.wait.until_url_contains("/order/failure/")
