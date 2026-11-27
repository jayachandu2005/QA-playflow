"""CheckoutPage Page Object."""

from __future__ import annotations

from selenium.webdriver.common.by import By

from automation.pages.base_page import BasePage
from automation.utils.test_data import CustomerData


class CheckoutPage(BasePage):
    """Interactions for customer/shipping details, payment method selection, and order submission."""

    NAME_INPUT = (By.ID, "customer-name")
    EMAIL_INPUT = (By.ID, "customer-email")
    PHONE_INPUT = (By.ID, "customer-phone")
    PINCODE_INPUT = (By.ID, "shipping-pincode")
    ADDRESS_INPUT = (By.ID, "shipping-address")
    CITY_INPUT = (By.ID, "shipping-city")
    STATE_INPUT = (By.ID, "shipping-state")
    EXPECTED_TOTAL_HIDDEN = (By.ID, "expected-total-paise")
    CHECKOUT_TOTAL = (By.ID, "checkout-total")
    PLACE_ORDER_BTN = (By.ID, "place-order-btn")
    CHECKOUT_ERROR = (By.ID, "checkout-error")

    METHOD_RADIOS = {
        "card": (By.ID, "payment-method-card"),
        "upi": (By.ID, "payment-method-upi"),
        "netbanking": (By.ID, "payment-method-netbanking"),
    }

    def fill_customer_details(self, customer: CustomerData) -> None:
        self.type_text(self.NAME_INPUT, customer.name)
        self.type_text(self.EMAIL_INPUT, customer.email)
        self.type_text(self.PHONE_INPUT, customer.phone)
        self.type_text(self.PINCODE_INPUT, customer.pincode)
        self.type_text(self.ADDRESS_INPUT, customer.address)
        self.type_text(self.CITY_INPUT, customer.city)
        self.type_text(self.STATE_INPUT, customer.state)

    def select_payment_method(self, method: str = "card") -> None:
        locator = self.METHOD_RADIOS[method.lower()]
        self.click(locator)

    def get_total_paise(self) -> int:
        return int(self.get_attribute(self.CHECKOUT_TOTAL, "data-paise"))

    def tamper_expected_total_paise(self, forged_paise: int) -> None:
        """Simulate a tampered client-side total payload for security/integrity testing."""
        hidden = self.wait.until_present(self.EXPECTED_TOTAL_HIDDEN)
        self.driver.execute_script("arguments[0].value = arguments[1];", hidden, str(forged_paise))

    def submit_order(self, expect_redirect: bool = True) -> None:
        self.click(self.PLACE_ORDER_BTN)
        if expect_redirect:
            self.wait.until_url_contains("/payment/")
        else:
            self.wait.until_visible(self.CHECKOUT_ERROR)

    def get_error_message(self) -> str:
        return self.get_text(self.CHECKOUT_ERROR)
