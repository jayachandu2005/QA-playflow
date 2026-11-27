"""Independent test data builders and sandbox payment credentials."""

from __future__ import annotations

import uuid
from dataclasses import dataclass


@dataclass(frozen=True)
class CustomerData:
    name: str
    email: str
    phone: str
    address: str
    city: str
    state: str
    pincode: str


@dataclass(frozen=True)
class CardData:
    number: str
    expiry: str
    cvv: str
    holder_name: str


class TestDataFactory:
    """Factory for isolated per-test customer and sandbox payment inputs."""

    VALID_OTP = "123456"
    INVALID_OTP = "000000"
    FAIL_OTP = "999999"
    PENDING_OTP = "777777"

    CARD_SUCCESS = CardData("4000000000000001", "12/29", "123", "Aarav Sharma")
    CARD_DECLINE = CardData("4000000000000002", "12/29", "456", "Aarav Sharma")
    CARD_PENDING = CardData("4000000000000003", "12/29", "789", "Aarav Sharma")

    UPI_SUCCESS = "success@payflow"
    UPI_FAIL = "fail@payflow"
    UPI_PENDING = "pending@payflow"

    @staticmethod
    def unique_customer(tag: str = "qa") -> CustomerData:
        token = uuid.uuid4().hex[:6]
        return CustomerData(
            name=f"Aarav QA {token}",
            email=f"aarav.{tag}.{token}@payflow.example.com",
            phone="9876543210",
            address="42 Residency Road, Indiranagar",
            city="Bengaluru",
            state="Karnataka",
            pincode="560001",
        )
