"""Payment gateway integration for PayFlow Demo Store.

Supports:
1. Razorpay Test Mode (official SDK + HMAC signature verification + payment fetch)
   when rzp_test_* credentials are configured.
2. Local Simulated Payment Gateway (explicitly labelled, no external credentials)
   with realistic Card/UPI/NetBanking checkout, 3DS OTP challenge, HMAC-SHA256
   verification, and deterministic success/failure/cancel/pending test flows.
"""

from __future__ import annotations

import hashlib
import hmac
import uuid
from dataclasses import dataclass
from typing import Any

import razorpay

from config.settings import Settings


@dataclass(frozen=True)
class GatewayOrderResult:
    provider: str
    gateway_order_id: str
    amount_paise: int
    currency: str
    is_simulated: bool
    public_key: str | None = None
    attempt_id: str | None = None


@dataclass(frozen=True)
class PaymentVerificationResult:
    verified: bool
    payment_status: str   # PAID | FAILED | CANCELLED | PENDING
    order_status: str     # CONFIRMED | FAILED | CANCELLED | PAYMENT_PENDING
    gateway_payment_id: str
    failure_reason: str | None = None


def compute_hmac_sha256(secret: str, message: str) -> str:
    """Compute hex HMAC-SHA256 signature."""
    return hmac.new(secret.encode("utf-8"), message.encode("utf-8"), hashlib.sha256).hexdigest()


class LocalSimulatedGateway:
    """Deterministic local payment gateway simulator for offline/CI QA automation."""

    VALID_TEST_OTP = "123456"
    FAIL_TEST_OTP = "999999"
    PENDING_TEST_OTP = "777777"

    FAIL_CARDS = {"4000000000000002", "5100000000000002"}
    PENDING_CARDS = {"4000000000000003"}
    FAIL_UPI_IDS = {"fail@payflow", "failure@payflow"}
    PENDING_UPI_IDS = {"pending@payflow", "timeout@payflow"}

    def __init__(self, secret: str):
        self.secret = secret

    def create_order(self, order_ref: str, amount_paise: int, currency: str = "INR") -> GatewayOrderResult:
        gw_order_id = f"sim_order_{uuid.uuid4().hex[:14]}"
        attempt_id = f"sim_att_{uuid.uuid4().hex[:14]}"
        return GatewayOrderResult(
            provider="simulator",
            gateway_order_id=gw_order_id,
            amount_paise=amount_paise,
            currency=currency,
            is_simulated=True,
            attempt_id=attempt_id,
        )

    def sign_payment(self, gateway_order_id: str, gateway_payment_id: str) -> str:
        payload = f"{gateway_order_id}|{gateway_payment_id}"
        return compute_hmac_sha256(self.secret, payload)

    def verify_signature(self, gateway_order_id: str, gateway_payment_id: str, signature: str) -> bool:
        expected = self.sign_payment(gateway_order_id, gateway_payment_id)
        return hmac.compare_digest(expected, signature)

    def classify_instrument(
        self,
        payment_method: str,
        card_number: str = "",
        upi_id: str = "",
        selected_scenario: str = "auto",
    ) -> tuple[str, str]:
        """Return (scenario, masked_instrument) based on test credentials or explicit scenario."""
        scenario = (selected_scenario or "auto").strip().lower()
        method = (payment_method or "card").strip().lower()

        if method == "upi":
            upi_clean = upi_id.strip().lower() or "success@payflow"
            if scenario == "auto":
                if upi_clean in self.FAIL_UPI_IDS:
                    scenario = "fail"
                elif upi_clean in self.PENDING_UPI_IDS:
                    scenario = "pending"
                else:
                    scenario = "success"
            return scenario, upi_clean

        if method == "netbanking":
            bank_label = "PayFlow Demo Bank"
            if scenario == "auto":
                scenario = "success"
            return scenario, bank_label

        digits = "".join(ch for ch in card_number if ch.isdigit())
        last4 = digits[-4:] if len(digits) >= 4 else "1111"
        masked = f"CARD •••• {last4}"
        if scenario == "auto":
            if digits in self.FAIL_CARDS:
                scenario = "fail"
            elif digits in self.PENDING_CARDS:
                scenario = "pending"
            else:
                scenario = "success"
        return scenario, masked


class RazorpayTestGateway:
    """Official Razorpay Test Mode integration (never live mode)."""

    def __init__(self, key_id: str, key_secret: str):
        if not key_id.startswith("rzp_test_"):
            raise ValueError("Only Razorpay Test Mode keys (rzp_test_*) are permitted.")
        self.key_id = key_id
        self.key_secret = key_secret
        self.client = razorpay.Client(auth=(key_id, key_secret))

    def create_order(self, order_ref: str, amount_paise: int, currency: str = "INR") -> GatewayOrderResult:
        rzp_order = self.client.order.create(
            {
                "amount": int(amount_paise),
                "currency": currency,
                "receipt": order_ref,
                "payment_capture": 1,
                "notes": {"environment": "qa_test_mode", "order_ref": order_ref},
            }
        )
        return GatewayOrderResult(
            provider="razorpay",
            gateway_order_id=rzp_order["id"],
            amount_paise=int(rzp_order["amount"]),
            currency=rzp_order["currency"],
            is_simulated=False,
            public_key=self.key_id,
        )

    def verify_and_fetch_payment(
        self,
        gateway_order_id: str,
        gateway_payment_id: str,
        signature: str,
        expected_amount_paise: int,
    ) -> PaymentVerificationResult:
        try:
            self.client.utility.verify_payment_signature(
                {
                    "razorpay_order_id": gateway_order_id,
                    "razorpay_payment_id": gateway_payment_id,
                    "razorpay_signature": signature,
                }
            )
        except Exception as exc:
            return PaymentVerificationResult(
                verified=False,
                payment_status="FAILED",
                order_status="FAILED",
                gateway_payment_id=gateway_payment_id,
                failure_reason=f"Razorpay signature verification failed: {exc}",
            )

        payment = self.client.payment.fetch(gateway_payment_id)
        status = (payment.get("status") or "").lower()
        paid_amount = int(payment.get("amount") or 0)

        if paid_amount != int(expected_amount_paise):
            return PaymentVerificationResult(
                verified=False,
                payment_status="FAILED",
                order_status="FAILED",
                gateway_payment_id=gateway_payment_id,
                failure_reason=f"Amount mismatch: expected {expected_amount_paise}, got {paid_amount}",
            )

        if status == "authorized":
            payment = self.client.payment.capture(gateway_payment_id, paid_amount)
            status = (payment.get("status") or "").lower()

        if status == "captured":
            return PaymentVerificationResult(
                verified=True,
                payment_status="PAID",
                order_status="CONFIRMED",
                gateway_payment_id=gateway_payment_id,
            )

        if status in {"created", "pending"}:
            return PaymentVerificationResult(
                verified=False,
                payment_status="PENDING",
                order_status="PAYMENT_PENDING",
                gateway_payment_id=gateway_payment_id,
                failure_reason="Payment is still pending confirmation at the bank.",
            )

        return PaymentVerificationResult(
            verified=False,
            payment_status="FAILED",
            order_status="FAILED",
            gateway_payment_id=gateway_payment_id,
            failure_reason=payment.get("error_description") or f"Payment status: {status}",
        )


def build_gateway(settings: Settings) -> tuple[str, LocalSimulatedGateway | RazorpayTestGateway]:
    """Instantiate the active payment gateway from settings."""
    active = settings.active_gateway
    if active == "razorpay":
        return "razorpay", RazorpayTestGateway(settings.razorpay_key_id, settings.razorpay_key_secret)
    return "simulator", LocalSimulatedGateway(settings.simulator_secret)
