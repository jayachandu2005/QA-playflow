"""Order integrity, idempotency, status transitions, and history tests (Scenarios 7, 9, 10, 11, 12)."""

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


def _complete_paid_order(
    driver,
    live_server: str,
    settings: Settings,
    product_id: int = 1,
    quantity: int = 1,
    tag: str = "integrity",
) -> tuple[str, str]:
    product_page = ProductPage(driver, live_server, settings.explicit_wait_seconds).open_product_detail(product_id)
    product_page.add_to_cart(quantity=quantity)
    product_page.proceed_to_cart_from_detail()

    cart = CartPage(driver, live_server, settings.explicit_wait_seconds)
    cart.proceed_to_checkout()

    checkout = CheckoutPage(driver, live_server, settings.explicit_wait_seconds)
    checkout.fill_customer_details(TestDataFactory.unique_customer(tag))
    checkout.select_payment_method("card")
    checkout.submit_order(expect_redirect=True)

    payment = PaymentPage(driver, live_server, settings.explicit_wait_seconds)
    order_ref = payment.get_order_ref()
    payment.proceed_to_gateway()
    payment.enter_card_and_continue(TestDataFactory.CARD_SUCCESS)

    otp = OTPPage(driver, live_server, settings.explicit_wait_seconds).wait_until_loaded()
    otp.submit_otp(TestDataFactory.VALID_OTP, expect_redirect=True)

    confirm = OrderConfirmationPage(driver, live_server, settings.explicit_wait_seconds)
    assert confirm.is_success_page()
    return order_ref, confirm.get_transaction_ref()


@pytest.mark.integrity
def test_duplicate_payment_attempt(
    driver,
    live_server: str,
    api_client: StoreApiClient,
    settings: Settings,
    evidence: dict[str, str],
) -> None:
    """Scenario 7: Prevent duplicate payment via UI guard and backend 409 Conflict enforcement."""
    order_ref, tx_ref = _complete_paid_order(driver, live_server, settings, product_id=1, tag="dup")
    evidence["Order Ref"] = order_ref
    evidence["Transaction Ref"] = tx_ref

    # Re-visiting payment page must block further payment
    payment = PaymentPage(driver, live_server, settings.explicit_wait_seconds).open_for_order(order_ref)
    assert payment.is_duplicate_payment_blocked()
    assert not payment.is_start_button_enabled()

    # Direct backend API replay must also reject with 409 Conflict
    create_resp = api_client.create_payment_order_raw(order_ref)
    assert create_resp.status_code == 409
    assert create_resp.json()["error"] == "DUPLICATE_PAYMENT_BLOCKED"

    verify_resp = api_client.verify_payment_raw(order_ref, "sim_order_replay", tx_ref, "forged")
    assert verify_resp.status_code == 409
    assert verify_resp.json()["error"] == "DUPLICATE_PAYMENT_BLOCKED"

    assert api_client.count_paid_payments_in_db(order_ref) == 1


@pytest.mark.integrity
def test_incorrect_order_total(
    driver,
    live_server: str,
    api_client: StoreApiClient,
    settings: Settings,
) -> None:
    """Scenario 9: Reject tampered/incorrect order totals in both checkout UI and payment API."""
    product_page = ProductPage(driver, live_server, settings.explicit_wait_seconds).open_product_detail(2)
    product_page.add_to_cart(quantity=1)
    product_page.proceed_to_cart_from_detail()

    cart = CartPage(driver, live_server, settings.explicit_wait_seconds)
    cart.proceed_to_checkout()

    checkout = CheckoutPage(driver, live_server, settings.explicit_wait_seconds)
    assert checkout.get_total_paise() == 349900
    checkout.fill_customer_details(TestDataFactory.unique_customer("tamper"))
    # Tamper client-side expected total to ₹1.00 (100 paise)
    checkout.tamper_expected_total_paise(100)
    checkout.submit_order(expect_redirect=False)

    err = checkout.get_error_message()
    assert "ORDER_TOTAL_MISMATCH" in err

    # Submit valid checkout and verify payment API also blocks mismatched total
    checkout.tamper_expected_total_paise(349900)
    checkout.submit_order(expect_redirect=True)
    order_ref = PaymentPage(driver, live_server, settings.explicit_wait_seconds).get_order_ref()

    mismatch_resp = api_client.create_payment_order_raw(order_ref, expected_total_paise=100)
    assert mismatch_resp.status_code == 400
    assert mismatch_resp.json()["error"] == "ORDER_TOTAL_MISMATCH"


@pytest.mark.integrity
def test_order_confirmation_verification(
    driver,
    live_server: str,
    api_client: StoreApiClient,
    settings: Settings,
    evidence: dict[str, str],
) -> None:
    """Scenario 10: Verify order confirmation page details match authoritative backend records."""
    order_ref, tx_ref = _complete_paid_order(driver, live_server, settings, product_id=2, quantity=2, tag="confirm")
    evidence["Order Ref"] = order_ref
    evidence["Transaction Ref"] = tx_ref

    confirm = OrderConfirmationPage(driver, live_server, settings.explicit_wait_seconds)
    assert confirm.get_order_ref() == order_ref
    assert confirm.get_transaction_ref() == tx_ref
    assert confirm.get_payment_status() == "PAID"
    assert confirm.get_order_status() == "CONFIRMED"
    assert confirm.get_order_total_text() == "₹6,998"

    api_order = api_client.get_order_status(order_ref)
    assert api_order["total_paise"] == 699800
    assert api_order["payment_status"] == "PAID"
    assert api_order["order_status"] == "CONFIRMED"
    assert api_order["items"][0]["quantity"] == 2
    assert api_order["items"][0]["product_name"] == "Mechanical Gaming Keyboard"


@pytest.mark.integrity
def test_payment_status_verification(
    driver,
    live_server: str,
    api_client: StoreApiClient,
    settings: Settings,
    evidence: dict[str, str],
) -> None:
    """Scenario 11: Verify payment state transitions (UNPAID -> FAILED -> retry PAID) in API and DB."""
    product_page = ProductPage(driver, live_server, settings.explicit_wait_seconds).open_product_detail(1)
    product_page.add_to_cart(quantity=1)
    product_page.proceed_to_cart_from_detail()
    CartPage(driver, live_server, settings.explicit_wait_seconds).proceed_to_checkout()

    checkout = CheckoutPage(driver, live_server, settings.explicit_wait_seconds)
    checkout.fill_customer_details(TestDataFactory.unique_customer("status"))
    checkout.submit_order(expect_redirect=True)

    payment = PaymentPage(driver, live_server, settings.explicit_wait_seconds)
    order_ref = payment.get_order_ref()
    evidence["Order Ref"] = order_ref

    # Initial status must be UNPAID / CREATED
    initial_state = api_client.get_order_status(order_ref)
    assert initial_state["payment_status"] == "UNPAID"
    assert initial_state["order_status"] == "CREATED"

    # Attempt 1 fails with OTP 999999
    payment.proceed_to_gateway()
    payment.enter_card_and_continue(TestDataFactory.CARD_SUCCESS)
    otp = OTPPage(driver, live_server, settings.explicit_wait_seconds).wait_until_loaded()
    otp.submit_otp(TestDataFactory.FAIL_OTP, expect_redirect=True)

    failed_state = api_client.get_order_status(order_ref)
    assert failed_state["payment_status"] == "FAILED"
    assert failed_state["order_status"] == "FAILED"

    # Retry payment from Failure page and succeed
    outcome = OrderConfirmationPage(driver, live_server, settings.explicit_wait_seconds)
    outcome.click(outcome.RETRY_PAYMENT_BTN)
    payment.proceed_to_gateway()
    payment.enter_card_and_continue(TestDataFactory.CARD_SUCCESS)
    otp.wait_until_loaded().submit_otp(TestDataFactory.VALID_OTP, expect_redirect=True)

    paid_state = api_client.get_order_status(order_ref)
    assert paid_state["payment_status"] == "PAID"
    assert paid_state["order_status"] == "CONFIRMED"
    assert api_client.count_paid_payments_in_db(order_ref) == 1


@pytest.mark.integrity
def test_order_history_verification(
    driver,
    live_server: str,
    settings: Settings,
    evidence: dict[str, str],
) -> None:
    """Scenario 12: Verify placed order appears in Order History with accurate status and transaction ref."""
    order_ref, tx_ref = _complete_paid_order(driver, live_server, settings, product_id=7, tag="history")
    evidence["Order Ref"] = order_ref
    evidence["Transaction Ref"] = tx_ref

    history = OrderConfirmationPage(driver, live_server, settings.explicit_wait_seconds).open_history()
    history.search_order_history(order_ref, status="PAID")
    assert history.is_order_in_history(order_ref)
    assert history.get_history_status(order_ref) == "PAID"
    assert history.get_history_transaction_ref(order_ref) == tx_ref
