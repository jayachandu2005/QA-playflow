"""SQLite database initialization and persistence layer for PayFlow Demo Store."""

from __future__ import annotations

import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from demo_store.catalog import PRODUCTS


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


class Database:
    """Thread-safe SQLite repository for products, orders, payments, and simulator state."""

    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.init_schema()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, timeout=15.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS products (
                    id INTEGER PRIMARY KEY,
                    sku TEXT UNIQUE NOT NULL,
                    name TEXT NOT NULL,
                    category TEXT NOT NULL,
                    price_paise INTEGER NOT NULL,
                    stock INTEGER NOT NULL,
                    badge TEXT NOT NULL,
                    description TEXT NOT NULL,
                    specs TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS orders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    order_ref TEXT UNIQUE NOT NULL,
                    customer_name TEXT NOT NULL,
                    customer_email TEXT NOT NULL,
                    customer_phone TEXT NOT NULL,
                    shipping_address TEXT NOT NULL,
                    shipping_city TEXT NOT NULL,
                    shipping_state TEXT NOT NULL,
                    shipping_pincode TEXT NOT NULL,
                    payment_method TEXT NOT NULL,
                    subtotal_paise INTEGER NOT NULL,
                    shipping_paise INTEGER NOT NULL,
                    tax_paise INTEGER NOT NULL DEFAULT 0,
                    total_paise INTEGER NOT NULL,
                    order_status TEXT NOT NULL DEFAULT 'CREATED',
                    payment_status TEXT NOT NULL DEFAULT 'UNPAID',
                    gateway_provider TEXT NOT NULL DEFAULT 'simulator',
                    gateway_order_id TEXT,
                    gateway_payment_id TEXT,
                    idempotency_key TEXT UNIQUE,
                    failure_reason TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS order_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    order_id INTEGER NOT NULL,
                    product_id INTEGER NOT NULL,
                    product_name TEXT NOT NULL,
                    unit_price_paise INTEGER NOT NULL,
                    quantity INTEGER NOT NULL,
                    line_total_paise INTEGER NOT NULL,
                    FOREIGN KEY(order_id) REFERENCES orders(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS payments (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    order_id INTEGER NOT NULL,
                    order_ref TEXT NOT NULL,
                    gateway_provider TEXT NOT NULL,
                    gateway_order_id TEXT NOT NULL,
                    gateway_payment_id TEXT UNIQUE,
                    payment_method TEXT NOT NULL,
                    amount_paise INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    otp_attempts INTEGER NOT NULL DEFAULT 0,
                    signature_verified INTEGER NOT NULL DEFAULT 0,
                    is_simulated INTEGER NOT NULL DEFAULT 1,
                    failure_reason TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(order_id) REFERENCES orders(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS simulator_sessions (
                    attempt_id TEXT PRIMARY KEY,
                    order_ref TEXT NOT NULL,
                    gateway_order_id TEXT NOT NULL,
                    payment_method TEXT NOT NULL,
                    amount_paise INTEGER NOT NULL,
                    scenario TEXT NOT NULL DEFAULT 'auto',
                    masked_instrument TEXT,
                    otp_code TEXT NOT NULL DEFAULT '123456',
                    otp_attempts INTEGER NOT NULL DEFAULT 0,
                    max_otp_attempts INTEGER NOT NULL DEFAULT 3,
                    status TEXT NOT NULL DEFAULT 'CREATED',
                    failure_reason TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                """
            )
            self._seed_products(conn)

    def _seed_products(self, conn: sqlite3.Connection) -> None:
        for p in PRODUCTS:
            conn.execute(
                """
                INSERT INTO products (id, sku, name, category, price_paise, stock, badge, description, specs)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    sku=excluded.sku,
                    name=excluded.name,
                    category=excluded.category,
                    price_paise=excluded.price_paise,
                    stock=excluded.stock,
                    badge=excluded.badge,
                    description=excluded.description,
                    specs=excluded.specs
                """,
                (
                    p.id,
                    p.sku,
                    p.name,
                    p.category,
                    p.price_paise,
                    p.stock,
                    p.badge,
                    p.description,
                    "|".join(p.specs),
                ),
            )

    def reset_transactional_data(self) -> None:
        """Clear orders, order_items, payments, and simulator_sessions for clean test runs."""
        with self.connect() as conn:
            conn.execute("DELETE FROM simulator_sessions;")
            conn.execute("DELETE FROM payments;")
            conn.execute("DELETE FROM order_items;")
            conn.execute("DELETE FROM orders;")

    # --- Products ---
    def list_products(self, query: str = "", category: str = "") -> list[dict[str, Any]]:
        sql = "SELECT * FROM products WHERE 1=1"
        params: list[Any] = []
        if query:
            sql += " AND (LOWER(name) LIKE ? OR LOWER(description) LIKE ? OR LOWER(category) LIKE ?)"
            like = f"%{query.strip().lower()}%"
            params.extend([like, like, like])
        if category and category.lower() != "all":
            sql += " AND LOWER(category) = ?"
            params.append(category.strip().lower())
        sql += " ORDER BY id ASC"
        with self.connect() as conn:
            rows = conn.execute(sql, params).fetchall()
            return [self._row_to_product(r) for r in rows]

    def get_product(self, product_id: int) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
            return self._row_to_product(row) if row else None

    def list_categories(self) -> list[str]:
        with self.connect() as conn:
            rows = conn.execute("SELECT DISTINCT category FROM products ORDER BY category ASC").fetchall()
            return [r["category"] for r in rows]

    @staticmethod
    def _row_to_product(row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        d["specs_list"] = d["specs"].split("|") if d.get("specs") else []
        d["price_rupees"] = d["price_paise"] / 100.0
        d["formatted_price"] = f"₹{d['price_paise'] // 100:,}"
        return d

    # --- Orders ---
    def create_order(
        self,
        customer: dict[str, str],
        items: list[dict[str, Any]],
        totals: dict[str, Any],
        payment_method: str,
        gateway_provider: str,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        now = _utc_now()
        with self.connect() as conn:
            if idempotency_key:
                existing = conn.execute(
                    "SELECT * FROM orders WHERE idempotency_key = ?", (idempotency_key,)
                ).fetchone()
                if existing:
                    return self.get_order_by_ref(existing["order_ref"])  # type: ignore[return-value]

            order_ref = f"PF-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
            cur = conn.execute(
                """
                INSERT INTO orders (
                    order_ref, customer_name, customer_email, customer_phone,
                    shipping_address, shipping_city, shipping_state, shipping_pincode,
                    payment_method, subtotal_paise, shipping_paise, tax_paise, total_paise,
                    order_status, payment_status, gateway_provider, idempotency_key,
                    created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'CREATED', 'UNPAID', ?, ?, ?, ?)
                """,
                (
                    order_ref,
                    customer["name"],
                    customer["email"],
                    customer["phone"],
                    customer["address"],
                    customer["city"],
                    customer["state"],
                    customer["pincode"],
                    payment_method,
                    int(totals["subtotal_paise"]),
                    int(totals["shipping_paise"]),
                    int(totals["tax_paise"]),
                    int(totals["total_paise"]),
                    gateway_provider,
                    idempotency_key,
                    now,
                    now,
                ),
            )
            order_id = cur.lastrowid
            for item in items:
                line_total = int(item["price_paise"]) * int(item["quantity"])
                conn.execute(
                    """
                    INSERT INTO order_items (
                        order_id, product_id, product_name, unit_price_paise, quantity, line_total_paise
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        order_id,
                        int(item["product_id"]),
                        item["name"],
                        int(item["price_paise"]),
                        int(item["quantity"]),
                        line_total,
                    ),
                )
        return self.get_order_by_ref(order_ref)  # type: ignore[return-value]

    def get_order_by_ref(self, order_ref: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            order_row = conn.execute("SELECT * FROM orders WHERE order_ref = ?", (order_ref,)).fetchone()
            if not order_row:
                return None
            order = dict(order_row)
            items = conn.execute(
                "SELECT * FROM order_items WHERE order_id = ? ORDER BY id ASC", (order["id"],)
            ).fetchall()
            payments = conn.execute(
                "SELECT * FROM payments WHERE order_id = ? ORDER BY id DESC", (order["id"],)
            ).fetchall()
            order["items"] = [dict(i) for i in items]
            order["payments"] = [dict(p) for p in payments]
            return order

    def get_order_by_gateway_order_id(self, gateway_order_id: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT order_ref FROM orders WHERE gateway_order_id = ?", (gateway_order_id,)
            ).fetchone()
            if not row:
                return None
        return self.get_order_by_ref(row["order_ref"])

    def list_orders(self, search: str = "", status: str = "") -> list[dict[str, Any]]:
        sql = "SELECT * FROM orders WHERE 1=1"
        params: list[Any] = []
        if search:
            sql += " AND (UPPER(order_ref) LIKE ? OR LOWER(customer_email) LIKE ? OR LOWER(customer_name) LIKE ?)"
            s = search.strip()
            params.extend([f"%{s.upper()}%", f"%{s.lower()}%", f"%{s.lower()}%"])
        if status and status.upper() != "ALL":
            sql += " AND UPPER(payment_status) = ?"
            params.append(status.strip().upper())
        sql += " ORDER BY id DESC"
        with self.connect() as conn:
            rows = conn.execute(sql, params).fetchall()
            orders = []
            for r in rows:
                o = dict(r)
                items = conn.execute("SELECT * FROM order_items WHERE order_id = ?", (o["id"],)).fetchall()
                o["items"] = [dict(i) for i in items]
                orders.append(o)
            return orders

    def attach_gateway_order(
        self, order_ref: str, gateway_provider: str, gateway_order_id: str, payment_method: str, amount_paise: int
    ) -> None:
        now = _utc_now()
        with self.connect() as conn:
            order = conn.execute("SELECT id FROM orders WHERE order_ref = ?", (order_ref,)).fetchone()
            if not order:
                raise ValueError(f"Order not found: {order_ref}")
            conn.execute(
                """
                UPDATE orders
                SET gateway_provider = ?, gateway_order_id = ?, payment_method = ?,
                    order_status = 'PAYMENT_PENDING', updated_at = ?
                WHERE order_ref = ?
                """,
                (gateway_provider, gateway_order_id, payment_method, now, order_ref),
            )
            conn.execute(
                """
                INSERT INTO payments (
                    order_id, order_ref, gateway_provider, gateway_order_id,
                    payment_method, amount_paise, status, is_simulated, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, 'INITIATED', ?, ?, ?)
                """,
                (
                    order["id"],
                    order_ref,
                    gateway_provider,
                    gateway_order_id,
                    payment_method,
                    amount_paise,
                    1 if gateway_provider == "simulator" else 0,
                    now,
                    now,
                ),
            )

    def update_order_payment_state(
        self,
        order_ref: str,
        order_status: str,
        payment_status: str,
        gateway_order_id: str | None = None,
        gateway_payment_id: str | None = None,
        signature_verified: bool = False,
        failure_reason: str | None = None,
        otp_attempts: int | None = None,
    ) -> dict[str, Any]:
        now = _utc_now()
        with self.connect() as conn:
            order = conn.execute("SELECT * FROM orders WHERE order_ref = ?", (order_ref,)).fetchone()
            if not order:
                raise ValueError(f"Order not found: {order_ref}")

            if gateway_payment_id:
                existing_paid = conn.execute(
                    """
                    SELECT order_ref FROM payments
                    WHERE gateway_payment_id = ? AND status = 'PAID' AND order_ref != ?
                    """,
                    (gateway_payment_id, order_ref),
                ).fetchone()
                if existing_paid:
                    raise ValueError(f"Duplicate gateway_payment_id: {gateway_payment_id}")

            conn.execute(
                """
                UPDATE orders
                SET order_status = ?,
                    payment_status = ?,
                    gateway_payment_id = COALESCE(?, gateway_payment_id),
                    failure_reason = ?,
                    updated_at = ?
                WHERE order_ref = ?
                """,
                (order_status, payment_status, gateway_payment_id, failure_reason, now, order_ref),
            )

            target_gw_order = gateway_order_id or order["gateway_order_id"]
            if target_gw_order:
                latest_payment = conn.execute(
                    "SELECT id FROM payments WHERE gateway_order_id = ? ORDER BY id DESC LIMIT 1",
                    (target_gw_order,),
                ).fetchone()
                if latest_payment:
                    conn.execute(
                        """
                        UPDATE payments
                        SET status = ?,
                            gateway_payment_id = COALESCE(?, gateway_payment_id),
                            signature_verified = ?,
                            failure_reason = ?,
                            otp_attempts = COALESCE(?, otp_attempts),
                            updated_at = ?
                        WHERE id = ?
                        """,
                        (
                            payment_status,
                            gateway_payment_id,
                            1 if signature_verified else 0,
                            failure_reason,
                            otp_attempts,
                            now,
                            latest_payment["id"],
                        ),
                    )
        return self.get_order_by_ref(order_ref)  # type: ignore[return-value]

    def has_paid_payment(self, order_ref: str) -> bool:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT id FROM payments WHERE order_ref = ? AND status = 'PAID'", (order_ref,)
            ).fetchone()
            return row is not None

    def count_paid_payments(self, order_ref: str) -> int:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS cnt FROM payments WHERE order_ref = ? AND status = 'PAID'",
                (order_ref,),
            ).fetchone()
            return int(row["cnt"]) if row else 0

    # --- Simulator Sessions ---
    def create_simulator_session(
        self,
        attempt_id: str,
        order_ref: str,
        gateway_order_id: str,
        payment_method: str,
        amount_paise: int,
    ) -> dict[str, Any]:
        now = _utc_now()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO simulator_sessions (
                    attempt_id, order_ref, gateway_order_id, payment_method,
                    amount_paise, scenario, otp_code, otp_attempts, max_otp_attempts,
                    status, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, 'auto', '123456', 0, 3, 'CREATED', ?, ?)
                """,
                (attempt_id, order_ref, gateway_order_id, payment_method, amount_paise, now, now),
            )
        return self.get_simulator_session(attempt_id)  # type: ignore[return-value]

    def get_simulator_session(self, attempt_id: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM simulator_sessions WHERE attempt_id = ?", (attempt_id,)
            ).fetchone()
            return dict(row) if row else None

    def get_simulator_session_by_gateway_order(self, gateway_order_id: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM simulator_sessions WHERE gateway_order_id = ? ORDER BY created_at DESC LIMIT 1",
                (gateway_order_id,),
            ).fetchone()
            return dict(row) if row else None

    def update_simulator_session(self, attempt_id: str, **fields: Any) -> dict[str, Any]:
        if not fields:
            return self.get_simulator_session(attempt_id)  # type: ignore[return-value]
        fields["updated_at"] = _utc_now()
        assignments = ", ".join(f"{k} = ?" for k in fields)
        values = list(fields.values()) + [attempt_id]
        with self.connect() as conn:
            conn.execute(f"UPDATE simulator_sessions SET {assignments} WHERE attempt_id = ?", values)
        return self.get_simulator_session(attempt_id)  # type: ignore[return-value]
