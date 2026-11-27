"""Backend API and SQLite verification client for test assertions."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

import requests


class StoreApiClient:
    """Verifies order and payment state directly against backend APIs and SQLite."""

    def __init__(self, base_url: str, db_path: Path):
        self.base_url = base_url.rstrip("/")
        self.db_path = Path(db_path)

    def health(self) -> dict[str, Any]:
        resp = requests.get(f"{self.base_url}/api/health", timeout=5)
        resp.raise_for_status()
        return resp.json()

    def reset_test_data(self) -> None:
        resp = requests.post(f"{self.base_url}/api/test/reset", timeout=5)
        resp.raise_for_status()

    def get_order_status(self, order_ref: str) -> dict[str, Any]:
        resp = requests.get(f"{self.base_url}/api/orders/{order_ref}/status", timeout=5)
        resp.raise_for_status()
        return resp.json()

    def create_payment_order_raw(
        self,
        order_ref: str,
        payment_method: str = "card",
        expected_total_paise: int | None = None,
    ) -> requests.Response:
        payload: dict[str, Any] = {"order_ref": order_ref, "payment_method": payment_method}
        if expected_total_paise is not None:
            payload["expected_total_paise"] = expected_total_paise
        return requests.post(f"{self.base_url}/api/payment/create-order", json=payload, timeout=5)

    def verify_payment_raw(
        self,
        order_ref: str,
        gateway_order_id: str,
        gateway_payment_id: str,
        signature: str,
    ) -> requests.Response:
        return requests.post(
            f"{self.base_url}/api/payment/verify",
            json={
                "order_ref": order_ref,
                "gateway_order_id": gateway_order_id,
                "gateway_payment_id": gateway_payment_id,
                "signature": signature,
            },
            timeout=5,
        )

    def get_order_from_db(self, order_ref: str) -> dict[str, Any] | None:
        conn = sqlite3.connect(self.db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        try:
            row = conn.execute("SELECT * FROM orders WHERE order_ref = ?", (order_ref,)).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    def get_payments_from_db(self, order_ref: str) -> list[dict[str, Any]]:
        conn = sqlite3.connect(self.db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        try:
            rows = conn.execute(
                "SELECT * FROM payments WHERE order_ref = ? ORDER BY id ASC", (order_ref,)
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    def count_paid_payments_in_db(self, order_ref: str) -> int:
        conn = sqlite3.connect(self.db_path, timeout=10.0)
        try:
            row = conn.execute(
                "SELECT COUNT(*) FROM payments WHERE order_ref = ? AND status = 'PAID'",
                (order_ref,),
            ).fetchone()
            return int(row[0]) if row else 0
        finally:
            conn.close()
