"""Page Object Model classes for PayFlow Demo Store."""

from automation.pages.base_page import BasePage
from automation.pages.cart_page import CartPage
from automation.pages.checkout_page import CheckoutPage
from automation.pages.home_page import HomePage
from automation.pages.order_confirmation_page import OrderConfirmationPage
from automation.pages.otp_page import OTPPage
from automation.pages.payment_page import PaymentPage
from automation.pages.product_page import ProductPage

__all__ = [
    "BasePage",
    "HomePage",
    "ProductPage",
    "CartPage",
    "CheckoutPage",
    "PaymentPage",
    "OTPPage",
    "OrderConfirmationPage",
]
