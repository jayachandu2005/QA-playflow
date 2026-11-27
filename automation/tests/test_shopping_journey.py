"""Shopping journey & cart calculation tests (Scenarios 1 & 8)."""

from __future__ import annotations

import pytest

from automation.pages import (
    CartPage,
    CheckoutPage,
    HomePage,
    OrderConfirmationPage,
    OTPPage,
    PaymentPage,
    ProductPage,
)
from automation.utils.api_client import StoreApiClient
from automation.utils.logger import get_logger
from automation.utils.screenshot_utils import capture_screenshot
from automation.utils.test_data import TestDataFactory
from config.settings import Settings

logger = get_logger("payflow.tests.shopping")


@pytest.mark.e2e
@pytest.mark.smoke
def test_successful_shopping_journey(
    driver,
    live_server: str,
    api_client: StoreApiClient,
    settings: Settings,
    evidence: dict[str, str],
) -> None:
    """Scenario 1: Full E2E shopping journey from Home search to OTP confirmation & DB verification."""
    home = HomePage(driver, live_server, settings.explicit_wait_seconds).open()
    home.search_product("Wireless Headphones")

    product_page = ProductPage(driver, live_server, settings.explicit_wait_seconds)
    assert product_page.get_result_count() >= 1
    product_page.select_first_matching_product("Wireless Headphones")
    assert "Wireless Headphones" in product_page.get_detail_title()

    msg = product_page.add_to_cart(quantity=1)
    assert "added to cart" in msg.lower()
    assert product_page.get_nav_cart_count() == 1
    product_page.proceed_to_cart_from_detail()

    cart = CartPage(driver, live_server, settings.explicit_wait_seconds)
    assert cart.has_item(1)
    assert cart.get_total_paise() == 199900
    cart.proceed_to_checkout()

    customer = TestDataFactory.unique_customer("e2e")
    checkout = CheckoutPage(driver, live_server, settings.explicit_wait_seconds)
    checkout.fill_customer_details(customer)
    checkout.select_payment_method("card")
    checkout.submit_order(expect_redirect=True)

    payment = PaymentPage(driver, live_server, settings.explicit_wait_seconds)
    order_ref = payment.get_order_ref()
    assert order_ref.startswith("PF-")
    payment.proceed_to_gateway()
    payment.enter_card_and_continue(TestDataFactory.CARD_SUCCESS)

    otp = OTPPage(driver, live_server, settings.explicit_wait_seconds).wait_until_loaded()
    otp.submit_otp(TestDataFactory.VALID_OTP, expect_redirect=True)

    confirm = OrderConfirmationPage(driver, live_server, settings.explicit_wait_seconds)
    assert confirm.is_success_page()
    assert confirm.get_order_ref() == order_ref
    assert confirm.get_payment_status() == "PAID"
    assert confirm.get_order_status() == "CONFIRMED"
    tx_ref = confirm.get_transaction_ref()
    assert tx_ref.startswith("sim_pay_")

    evidence["Order Ref"] = order_ref
    evidence["Transaction Ref"] = tx_ref
    capture_screenshot(driver, settings.screenshots_dir, f"PASS_journey_{order_ref}")

    db_order = api_client.get_order_from_db(order_ref)
    assert db_order is not None
    assert db_order["payment_status"] == "PAID"
    assert db_order["order_status"] == "CONFIRMED"
    assert db_order["total_paise"] == 199900
    assert db_order["gateway_payment_id"] == tx_ref
    logger.info("Scenario 1 verified: order=%s tx=%s", order_ref, tx_ref)


@pytest.mark.e2e
def test_cart_quantity_verification(
    driver,
    live_server: str,
    settings: Settings,
) -> None:
    """Scenario 8: Verify cart item quantity updates, shipping threshold, multi-item totals, and removal."""
    product_page = ProductPage(driver, live_server, settings.explicit_wait_seconds)
    # Ergonomic Wireless Mouse = ₹899 (< ₹1,000 -> ₹99 shipping -> ₹998 total)
    product_page.open_product_detail(5)
    product_page.add_to_cart(quantity=1)
    product_page.proceed_to_cart_from_detail()

    cart = CartPage(driver, live_server, settings.explicit_wait_seconds)
    assert cart.has_item(5)
    assert cart.get_item_quantity(5) == 1
    assert cart.get_shipping_text() == "₹99"
    assert cart.get_total_paise() == 99800

    # Update quantity to 2 -> ₹1,798 (>= ₹1,000 -> Free shipping)
    cart.update_item_quantity(5, 2)
    assert cart.get_item_quantity(5) == 2
    assert cart.get_line_total_text(5) == "₹1,798"
    assert cart.get_shipping_text() == "Free"
    assert cart.get_total_paise() == 179800
    assert cart.get_nav_cart_count() == 2

    # Add Aluminum Laptop Stand (id=8, ₹799) -> ₹1,798 + ₹799 = ₹2,597
    product_page.open_product_detail(8)
    product_page.add_to_cart(quantity=1)
    product_page.proceed_to_cart_from_detail()
    assert cart.get_nav_cart_count() == 3
    assert cart.get_total_paise() == 259700

    # Remove Laptop Stand -> back to ₹1,798
    cart.remove_item(8)
    assert not cart.has_item(8)
    assert cart.get_total_paise() == 179800
    assert cart.get_nav_cart_count() == 2

    # Remove Mouse -> empty cart
    cart.remove_item(5)
    assert cart.is_empty()
    assert cart.get_nav_cart_count() == 0
