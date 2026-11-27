"""OTPPage Page Object for 2FA / 3DS authentication."""

from __future__ import annotations

from selenium.webdriver.common.by import By

from automation.pages.base_page import BasePage


class OTPPage(BasePage):
    """Interactions for the simulated 3DS OTP second-factor authentication page."""

    OTP_BANK_NAME = (By.ID, "otp-bank-name")
    OTP_ORDER_REF = (By.ID, "otp-order-ref")
    OTP_AMOUNT = (By.ID, "otp-amount")
    OTP_INPUT = (By.ID, "otp-input")
    OTP_SUBMIT_BTN = (By.ID, "otp-submit-btn")
    OTP_RESEND_BTN = (By.ID, "otp-resend-btn")
    OTP_CANCEL_BTN = (By.ID, "otp-cancel-btn")
    OTP_ERROR = (By.ID, "otp-error")
    OTP_RESEND_MSG = (By.ID, "otp-resend-msg")

    def wait_until_loaded(self) -> "OTPPage":
        self.wait.until_visible(self.OTP_INPUT)
        return self

    def submit_otp(self, otp_code: str, expect_redirect: bool = True) -> None:
        self.type_text(self.OTP_INPUT, otp_code)
        self.click(self.OTP_SUBMIT_BTN)
        if expect_redirect:
            self.wait.until_condition(
                lambda d: "/order/success/" in d.current_url or "/order/failure/" in d.current_url
            )
        else:
            self.wait.until_visible(self.OTP_ERROR)

    def resend_otp(self) -> str:
        self.click(self.OTP_RESEND_BTN)
        self.wait.until_visible(self.OTP_RESEND_MSG)
        return self.get_text(self.OTP_RESEND_MSG)

    def cancel_otp(self) -> None:
        self.click(self.OTP_CANCEL_BTN)
        self.wait.until_url_contains("/order/failure/")

    def get_error_message(self) -> str:
        return self.get_text(self.OTP_ERROR)
