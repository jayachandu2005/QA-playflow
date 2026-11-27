"""Payment gateway & OTP authentication flow tests (Scenarios 2, 3, 4, 5, 6)."""

from __future__ import annotations

import pytest

from automation.pages import (
    CartPage,
    CheckoutPage,
    OrderConfirmationPage,
    OTPPage,
    PaymentPage,
    ProductPage,
)
from automation.utils.api_client import StoreApiClient
from automation.utils.test_data import TestDataFactory
from config.settings import Settings


def _create_checkout_order(
    driver,
    live_server: str,
    settings: Settings,
    product_id: int = 1,
    payment_method: str = "card",
    tag: str = "pay",
) -> tuple[str, PaymentPage]:
    product_page = ProductPage(driver, live_server, settings.explicit_wait_seconds).open_product_detail(product_id)
    product_page.add_to_cart(quantity=1)
    product_page.proceed_to_cart_from_detail()

    cart = CartPage(driver, live_server, settings.explicit_wait_seconds)
    cart.proceed_to_checkout()

    checkout = CheckoutPage(driver, live_server, settings.explicit_wait_seconds)
    checkout.fill_customer_details(TestDataFactory.unique_customer(tag))
    checkout.select_payment_method(payment_method)
    checkout.submit_order(expect_redirect=True)

    payment = PaymentPage(driver, live_server, settings.explicit_wait_seconds)
    order_ref = payment.get_order_ref()
    return order_ref, payment


@pytest.mark.payment
@pytest.mark.smoke
def test_successful_test_payment(
    driver,
    live_server: str,
    api_client: StoreApiClient,
    settings: Settings,
    evidence: dict[str, str],
) -> None:
    """Scenario 2: Successful UPI test payment with OTP resend and backend signature verification."""
    order_ref, payment = _create_checkout_order(driver, live_server, settings, product_id=3, payment_method="upi", tag="upi")
    payment.proceed_to_gateway()
    payment.enter_upi_and_continue(TestDataFactory.UPI_SUCCESS)

    otp = OTPPage(driver, live_server, settings.explicit_wait_seconds).wait_until_loaded()
    resend_notice = otp.resend_otp()
    assert "sent" in resend_notice.lower()
    otp.submit_otp(TestDataFactory.VALID_OTP, expect_redirect=True)

    confirm = OrderConfirmationPage(driver, live_server, settings.explicit_wait_seconds)
    assert confirm.is_success_page()
    assert confirm.get_payment_status() == "PAID"
    tx_ref = confirm.get_transaction_ref()

    evidence["Order Ref"] = order_ref
    evidence["Transaction Ref"] = tx_ref

    payments = api_client.get_payments_from_db(order_ref)
    assert len(payments) == 1
    assert payments[0]["status"] == "PAID"
    assert payments[0]["signature_verified"] == 1
    assert payments[0]["gateway_payment_id"] == tx_ref


@pytest.mark.payment
def test_otp_authentication_failure(
    driver,
    live_server: str,
    api_client: StoreApiClient,
    settings: Settings,
    evidence: dict[str, str],
) -> None:
    """Scenario 3: Invalid OTP triggers authentication error and blocks payment after max attempts."""
    order_ref, payment = _create_checkout_order(driver, live_server, settings, product_id=1, tag="otpfail")
    payment.proceed_to_gateway()
    payment.enter_card_and_continue(TestDataFactory.CARD_SUCCESS)

    otp = OTPPage(driver, live_server, settings.explicit_wait_seconds).wait_until_loaded()
    # Attempt 1 & 2 stay on OTP page with explicit error feedback
    otp.submit_otp(TestDataFactory.INVALID_OTP, expect_redirect=False)
    assert "invalid otp" in otp.get_error_message().lower()

    otp.submit_otp(TestDataFactory.INVALID_OTP, expect_redirect=False)
    assert "1 attempt" in otp.get_error_message().lower()

    # Attempt 3 locks OTP authentication and fails the payment
    otp.submit_otp(TestDataFactory.INVALID_OTP, expect_redirect=True)

    outcome = OrderConfirmationPage(driver, live_server, settings.explicit_wait_seconds)
    assert outcome.is_failure_page()
    assert outcome.get_payment_status() == "FAILED"
    assert "maximum invalid otp attempts" in outcome.get_failure_reason().lower()

    evidence["Order Ref"] = order_ref
    db_order = api_client.get_order_from_db(order_ref)
    assert db_order is not None
    assert db_order["payment_status"] == "FAILED"
    assert db_order["order_status"] == "FAILED"
    assert api_client.count_paid_payments_in_db(order_ref) == 0


@pytest.mark.payment
def test_failed_payment(
    driver,
    live_server: str,
    api_client: StoreApiClient,
    settings: Settings,
    evidence: dict[str, str],
) -> None:
    """Scenario 4: Declined test card fails payment cleanly and preserves unpaid order state."""
    order_ref, payment = _create_checkout_order(driver, live_server, settings, product_id=2, tag="cardfail")
    payment.proceed_to_gateway()
    payment.enter_card_and_continue(TestDataFactory.CARD_DECLINE)

    otp = OTPPage(driver, live_server, settings.explicit_wait_seconds).wait_until_loaded()
    otp.submit_otp(TestDataFactory.VALID_OTP, expect_redirect=True)

    outcome = OrderConfirmationPage(driver, live_server, settings.explicit_wait_seconds)
    assert outcome.is_failure_page()
    assert outcome.get_payment_status() == "FAILED"
    assert "declined" in outcome.get_failure_reason().lower()

    evidence["Order Ref"] = order_ref
    db_order = api_client.get_order_from_db(order_ref)
    assert db_order is not None
    assert db_order["payment_status"] == "FAILED"
    assert db_order["order_status"] == "FAILED"


@pytest.mark.payment
def test_cancelled_payment(
    driver,
    live_server: str,
    api_client: StoreApiClient,
    settings: Settings,
    evidence: dict[str, str],
) -> None:
    """Scenario 5: Cancelling payment at the OTP stage marks order and payment as CANCELLED."""
    order_ref, payment = _create_checkout_order(driver, live_server, settings, product_id=4, tag="cancel")
    payment.proceed_to_gateway()
    payment.enter_card_and_continue(TestDataFactory.CARD_SUCCESS)

    otp = OTPPage(driver, live_server, settings.explicit_wait_seconds).wait_until_loaded()
    otp.cancel_otp()

    outcome = OrderConfirmationPage(driver, live_server, settings.explicit_wait_seconds)
    assert outcome.is_failure_page()
    assert "cancelled" in outcome.get_failure_heading().lower()
    assert outcome.get_payment_status() == "CANCELLED"

    evidence["Order Ref"] = order_ref
    status_json = api_client.get_order_status(order_ref)
    assert status_json["payment_status"] == "CANCELLED"
    assert status_json["order_status"] == "CANCELLED"


@pytest.mark.payment
def test_pending_payment(
    driver,
    live_server: str,
    api_client: StoreApiClient,
    settings: Settings,
    evidence: dict[str, str],
) -> None:
    """Scenario 6: Pending payment keeps order in PENDING state without prematurely marking PAID."""
    order_ref, payment = _create_checkout_order(driver, live_server, settings, product_id=6, tag="pending")
    payment.proceed_to_gateway()
    payment.enter_card_and_continue(TestDataFactory.CARD_PENDING)

    otp = OTPPage(driver, live_server, settings.explicit_wait_seconds).wait_until_loaded()
    otp.submit_otp(TestDataFactory.VALID_OTP, expect_redirect=True)

    outcome = OrderConfirmationPage(driver, live_server, settings.explicit_wait_seconds)
    assert outcome.is_failure_page()
    assert "pending" in outcome.get_failure_heading().lower()
    assert outcome.get_payment_status() == "PENDING"
    assert outcome.get_order_status() == "PAYMENT_PENDING"

    evidence["Order Ref"] = order_ref
    db_order = api_client.get_order_from_db(order_ref)
    assert db_order is not None
    assert db_order["payment_status"] == "PENDING"
    assert db_order["order_status"] == "PAYMENT_PENDING"
    assert api_client.count_paid_payments_in_db(order_ref) == 0
