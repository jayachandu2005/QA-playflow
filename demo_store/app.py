"""PayFlow Demo Store — Flask E-Commerce & Payment Sandbox Application."""

from __future__ import annotations

import os
import sys
import uuid
from pathlib import Path
from typing import Any

from flask import (
    Flask,
    abort,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

# Ensure project root is on sys.path when executed directly via `python demo_store/app.py`
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from config.settings import Settings, get_settings
from demo_store.catalog import calculate_cart_totals, format_inr
from demo_store.database import Database
from demo_store.payment_gateway import (
    LocalSimulatedGateway,
    RazorpayTestGateway,
    build_gateway,
)


def create_app(custom_settings: Settings | None = None) -> Flask:
    """Application factory for the PayFlow Demo Store."""
    settings = custom_settings or get_settings()
    app = Flask(
        __name__,
        template_folder="templates",
        static_folder="static",
    )
    app.secret_key = settings.flask_secret_key
    app.config["SETTINGS"] = settings
    app.config["TEMPLATES_AUTO_RELOAD"] = True

    db = Database(settings.resolve_database_path())
    app.config["DB"] = db

    @app.template_filter("inr")
    def inr_filter(paise: int | None) -> str:
        return format_inr(int(paise or 0))

    def _get_cart_items() -> list[dict[str, Any]]:
        raw_cart: dict[str, int] = session.get("cart", {})
        items: list[dict[str, Any]] = []
        cleaned_cart: dict[str, int] = {}
        for pid_str, qty in raw_cart.items():
            try:
                pid = int(pid_str)
                qty_int = int(qty)
            except (TypeError, ValueError):
                continue
            if qty_int <= 0:
                continue
            product = db.get_product(pid)
            if not product:
                continue
            cleaned_cart[str(pid)] = qty_int
            line_paise = product["price_paise"] * qty_int
            items.append(
                {
                    "product_id": product["id"],
                    "sku": product["sku"],
                    "name": product["name"],
                    "category": product["category"],
                    "price_paise": product["price_paise"],
                    "formatted_price": product["formatted_price"],
                    "quantity": qty_int,
                    "line_total_paise": line_paise,
                    "line_total_formatted": format_inr(line_paise),
                }
            )
        if cleaned_cart != raw_cart:
            session["cart"] = cleaned_cart
        return items

    @app.context_processor
    def inject_globals() -> dict[str, Any]:
        cart_raw: dict[str, int] = session.get("cart", {})
        cart_count = sum(int(q) for q in cart_raw.values() if int(q) > 0)
        provider_name = settings.active_gateway
        return {
            "cart_count": cart_count,
            "active_gateway": provider_name,
            "is_simulated_gateway": provider_name == "simulator",
        }

    # ------------------------------------------------------------------
    # Storefront Pages
    # ------------------------------------------------------------------

    @app.route("/")
    def home():
        products = db.list_products()
        categories = db.list_categories()
        return render_template("home.html", products=products[:4], all_products=products, categories=categories)

    @app.route("/products")
    def products_list():
        query = request.args.get("q", "").strip()
        category = request.args.get("category", "").strip()
        products = db.list_products(query=query, category=category)
        categories = db.list_categories()
        return render_template(
            "products.html",
            products=products,
            categories=categories,
            search_query=query,
            selected_category=category,
        )

    @app.route("/products/<int:product_id>")
    def product_detail(product_id: int):
        product = db.get_product(product_id)
        if not product:
            abort(404)
        return render_template("product_detail.html", product=product)

    @app.route("/cart")
    def cart_page():
        items = _get_cart_items()
        totals = calculate_cart_totals(items)
        return render_template("cart.html", items=items, totals=totals)

    @app.route("/checkout", methods=["GET", "POST"])
    def checkout_page():
        items = _get_cart_items()
        if not items:
            if request.method == "POST":
                return render_template(
                    "cart.html",
                    items=[],
                    totals=calculate_cart_totals([]),
                    error="Your cart is empty. Add a product before checking out.",
                ), 400
            return redirect(url_for("cart_page"))

        totals = calculate_cart_totals(items)
        if request.method == "GET":
            return render_template("checkout.html", items=items, totals=totals, form_data={}, error=None)

        form_data = {
            "name": request.form.get("customer_name", "").strip(),
            "email": request.form.get("customer_email", "").strip(),
            "phone": request.form.get("customer_phone", "").strip(),
            "address": request.form.get("shipping_address", "").strip(),
            "city": request.form.get("shipping_city", "").strip(),
            "state": request.form.get("shipping_state", "").strip(),
            "pincode": request.form.get("shipping_pincode", "").strip(),
        }
        payment_method = request.form.get("payment_method", "card").strip().lower()
        if payment_method not in {"card", "upi", "netbanking"}:
            payment_method = "card"

        missing = [k for k, v in form_data.items() if not v]
        if missing:
            return (
                render_template(
                    "checkout.html",
                    items=items,
                    totals=totals,
                    form_data=form_data,
                    error=f"Please complete all required fields: {', '.join(missing)}.",
                ),
                400,
            )

        submitted_total_raw = request.form.get("expected_total_paise", "").strip()
        if submitted_total_raw:
            try:
                submitted_total = int(submitted_total_raw)
            except ValueError:
                return (
                    render_template(
                        "checkout.html",
                        items=items,
                        totals=totals,
                        form_data=form_data,
                        error="ORDER_TOTAL_MISMATCH: Invalid order total format submitted.",
                    ),
                    400,
                )
            if submitted_total != int(totals["total_paise"]):
                return (
                    render_template(
                        "checkout.html",
                        items=items,
                        totals=totals,
                        form_data=form_data,
                        error=(
                            f"ORDER_TOTAL_MISMATCH: Submitted total ({format_inr(submitted_total)}) "
                            f"does not match authoritative cart total ({totals['total_formatted']})."
                        ),
                    ),
                    400,
                )

        idempotency_key = request.form.get("idempotency_key", "").strip() or None
        provider_name = settings.active_gateway
        order = db.create_order(
            customer=form_data,
            items=items,
            totals=totals,
            payment_method=payment_method,
            gateway_provider=provider_name,
            idempotency_key=idempotency_key,
        )
        session["cart"] = {}
        session.modified = True
        return redirect(url_for("payment_page", order_ref=order["order_ref"]))

    @app.route("/payment/<order_ref>")
    def payment_page(order_ref: str):
        order = db.get_order_by_ref(order_ref)
        if not order:
            abort(404)
        provider_name = settings.active_gateway
        duplicate_blocked = order["payment_status"] == "PAID"
        return render_template(
            "payment.html",
            order=order,
            provider_name=provider_name,
            razorpay_key_id=settings.razorpay_key_id if provider_name == "razorpay" else "",
            duplicate_blocked=duplicate_blocked,
        )

    # ------------------------------------------------------------------
    # Simulated Gateway Checkout & 3DS OTP Pages
    # ------------------------------------------------------------------

    @app.route("/gateway/checkout/<attempt_id>", methods=["GET", "POST"])
    def simulator_checkout(attempt_id: str):
        sim_session = db.get_simulator_session(attempt_id)
        if not sim_session:
            abort(404)
        order = db.get_order_by_ref(sim_session["order_ref"])
        if not order:
            abort(404)

        if order["payment_status"] == "PAID" or db.has_paid_payment(order["order_ref"]):
            return (
                render_template(
                    "order_failure.html",
                    order=order,
                    duplicate_error=True,
                    display_reason="DUPLICATE_PAYMENT_BLOCKED: This order has already been paid.",
                ),
                409,
            )

        if request.method == "GET":
            return render_template("gateway_sim.html", sim_session=sim_session, order=order, error=None)

        action = request.form.get("action", "pay").strip().lower()
        if action == "cancel":
            db.update_simulator_session(attempt_id, status="CANCELLED", failure_reason="Cancelled by user at gateway")
            db.update_order_payment_state(
                order_ref=order["order_ref"],
                order_status="CANCELLED",
                payment_status="CANCELLED",
                gateway_order_id=sim_session["gateway_order_id"],
                failure_reason="Payment cancelled by user at checkout.",
            )
            return redirect(url_for("order_failure_page", order_ref=order["order_ref"]))

        gw = LocalSimulatedGateway(settings.simulator_secret)
        method = request.form.get("payment_method", sim_session["payment_method"]).strip().lower()
        card_number = request.form.get("card_number", "").strip()
        upi_id = request.form.get("upi_id", "").strip()
        selected_scenario = request.form.get("scenario", "auto").strip().lower()

        if method == "card":
            digits = "".join(ch for ch in card_number if ch.isdigit())
            if len(digits) < 12:
                return (
                    render_template(
                        "gateway_sim.html",
                        sim_session=sim_session,
                        order=order,
                        error="Please enter a valid 16-digit test card number.",
                    ),
                    400,
                )
        elif method == "upi" and "@" not in upi_id:
            return (
                render_template(
                    "gateway_sim.html",
                    sim_session=sim_session,
                    order=order,
                    error="Please enter a valid test UPI ID (e.g. success@payflow).",
                ),
                400,
            )

        scenario, masked = gw.classify_instrument(
            payment_method=method,
            card_number=card_number,
            upi_id=upi_id,
            selected_scenario=selected_scenario,
        )
        db.update_simulator_session(
            attempt_id,
            payment_method=method,
            scenario=scenario,
            masked_instrument=masked,
            status="OTP_REQUIRED",
        )
        return redirect(url_for("simulator_otp", attempt_id=attempt_id))

    @app.route("/gateway/otp/<attempt_id>", methods=["GET", "POST"])
    def simulator_otp(attempt_id: str):
        sim_session = db.get_simulator_session(attempt_id)
        if not sim_session:
            abort(404)
        order = db.get_order_by_ref(sim_session["order_ref"])
        if not order:
            abort(404)

        if order["payment_status"] == "PAID" or db.has_paid_payment(order["order_ref"]):
            return (
                render_template(
                    "order_failure.html",
                    order=order,
                    duplicate_error=True,
                    display_reason="DUPLICATE_PAYMENT_BLOCKED: Payment already captured for this order.",
                ),
                409,
            )

        if request.method == "GET":
            return render_template(
                "otp_sim.html",
                sim_session=sim_session,
                order=order,
                error=None,
                resend_message=None,
            )

        action = request.form.get("action", "submit").strip().lower()
        if action == "cancel":
            db.update_simulator_session(attempt_id, status="CANCELLED", failure_reason="Cancelled at OTP authentication")
            db.update_order_payment_state(
                order_ref=order["order_ref"],
                order_status="CANCELLED",
                payment_status="CANCELLED",
                gateway_order_id=sim_session["gateway_order_id"],
                failure_reason="Payment cancelled during OTP authentication.",
            )
            return redirect(url_for("order_failure_page", order_ref=order["order_ref"]))

        if action == "resend":
            return render_template(
                "otp_sim.html",
                sim_session=sim_session,
                order=order,
                error=None,
                resend_message="A new simulated test OTP (123456) has been sent.",
            )

        entered_otp = request.form.get("otp", "").strip()
        gw = LocalSimulatedGateway(settings.simulator_secret)

        if entered_otp == gw.FAIL_TEST_OTP:
            attempts = int(sim_session["otp_attempts"]) + 1
            reason = "Bank ACS declined transaction during OTP authentication (simulated code 999999)."
            db.update_simulator_session(attempt_id, otp_attempts=attempts, status="FAILED", failure_reason=reason)
            db.update_order_payment_state(
                order_ref=order["order_ref"],
                order_status="FAILED",
                payment_status="FAILED",
                gateway_order_id=sim_session["gateway_order_id"],
                gateway_payment_id=f"sim_pay_{uuid.uuid4().hex[:12]}",
                failure_reason=reason,
                otp_attempts=attempts,
            )
            return redirect(url_for("order_failure_page", order_ref=order["order_ref"]))

        if entered_otp == gw.PENDING_TEST_OTP:
            attempts = int(sim_session["otp_attempts"]) + 1
            reason = "Payment awaiting final bank settlement confirmation (simulated pending OTP 777777)."
            db.update_simulator_session(attempt_id, otp_attempts=attempts, status="PENDING", failure_reason=reason)
            db.update_order_payment_state(
                order_ref=order["order_ref"],
                order_status="PAYMENT_PENDING",
                payment_status="PENDING",
                gateway_order_id=sim_session["gateway_order_id"],
                gateway_payment_id=f"sim_pay_{uuid.uuid4().hex[:12]}",
                failure_reason=reason,
                otp_attempts=attempts,
            )
            return redirect(url_for("order_failure_page", order_ref=order["order_ref"]))

        if entered_otp != sim_session["otp_code"]:
            attempts = int(sim_session["otp_attempts"]) + 1
            max_attempts = int(sim_session["max_otp_attempts"])
            if attempts >= max_attempts:
                reason = "OTP authentication failed: maximum invalid OTP attempts exceeded."
                db.update_simulator_session(attempt_id, otp_attempts=attempts, status="FAILED", failure_reason=reason)
                db.update_order_payment_state(
                    order_ref=order["order_ref"],
                    order_status="FAILED",
                    payment_status="FAILED",
                    gateway_order_id=sim_session["gateway_order_id"],
                    failure_reason=reason,
                    otp_attempts=attempts,
                )
                return redirect(url_for("order_failure_page", order_ref=order["order_ref"]))

            sim_session = db.update_simulator_session(attempt_id, otp_attempts=attempts)
            db.update_order_payment_state(
                order_ref=order["order_ref"],
                order_status="PAYMENT_PENDING",
                payment_status="UNPAID",
                gateway_order_id=sim_session["gateway_order_id"],
                failure_reason="Invalid OTP entered.",
                otp_attempts=attempts,
            )
            return (
                render_template(
                    "otp_sim.html",
                    sim_session=sim_session,
                    order=order,
                    error=f"Invalid OTP entered. {max_attempts - attempts} attempt(s) remaining.",
                    resend_message=None,
                ),
                401,
            )

        # Valid OTP entered: now evaluate instrument-level scenario (success / fail / pending)
        attempts = int(sim_session["otp_attempts"]) + 1
        scenario = sim_session["scenario"]
        sim_payment_id = f"sim_pay_{uuid.uuid4().hex[:14]}"

        if scenario == "fail":
            reason = f"Issuer bank declined payment for {sim_session.get('masked_instrument') or 'test instrument'}."
            db.update_simulator_session(attempt_id, otp_attempts=attempts, status="FAILED", failure_reason=reason)
            db.update_order_payment_state(
                order_ref=order["order_ref"],
                order_status="FAILED",
                payment_status="FAILED",
                gateway_order_id=sim_session["gateway_order_id"],
                gateway_payment_id=sim_payment_id,
                failure_reason=reason,
                otp_attempts=attempts,
            )
            return redirect(url_for("order_failure_page", order_ref=order["order_ref"]))

        if scenario == "pending":
            reason = f"Bank confirmation pending for {sim_session.get('masked_instrument') or 'test instrument'}."
            db.update_simulator_session(attempt_id, otp_attempts=attempts, status="PENDING", failure_reason=reason)
            db.update_order_payment_state(
                order_ref=order["order_ref"],
                order_status="PAYMENT_PENDING",
                payment_status="PENDING",
                gateway_order_id=sim_session["gateway_order_id"],
                gateway_payment_id=sim_payment_id,
                failure_reason=reason,
                otp_attempts=attempts,
            )
            return redirect(url_for("order_failure_page", order_ref=order["order_ref"]))

        signature = gw.sign_payment(sim_session["gateway_order_id"], sim_payment_id)
        if not gw.verify_signature(sim_session["gateway_order_id"], sim_payment_id, signature):
            abort(500)

        db.update_simulator_session(attempt_id, otp_attempts=attempts, status="PAID")
        db.update_order_payment_state(
            order_ref=order["order_ref"],
            order_status="CONFIRMED",
            payment_status="PAID",
            gateway_order_id=sim_session["gateway_order_id"],
            gateway_payment_id=sim_payment_id,
            signature_verified=True,
            failure_reason=None,
            otp_attempts=attempts,
        )
        return redirect(url_for("order_success_page", order_ref=order["order_ref"]))

    # ------------------------------------------------------------------
    # Order Outcome & History Pages
    # ------------------------------------------------------------------

    @app.route("/order/success/<order_ref>")
    def order_success_page(order_ref: str):
        order = db.get_order_by_ref(order_ref)
        if not order:
            abort(404)
        if order["payment_status"] != "PAID":
            return redirect(url_for("order_failure_page", order_ref=order_ref))
        return render_template("order_success.html", order=order)

    @app.route("/order/failure/<order_ref>")
    def order_failure_page(order_ref: str):
        order = db.get_order_by_ref(order_ref)
        if not order:
            abort(404)
        duplicate_error = request.args.get("duplicate") == "1"
        return render_template(
            "order_failure.html",
            order=order,
            duplicate_error=duplicate_error,
            display_reason=order.get("failure_reason") or "Payment was not completed.",
        )

    @app.route("/orders")
    def order_history_page():
        query = request.args.get("q", "").strip()
        status = request.args.get("status", "ALL").strip().upper()
        orders = db.list_orders(search=query, status=status)
        return render_template(
            "order_history.html",
            orders=orders,
            search_query=query,
            selected_status=status,
        )

    # ------------------------------------------------------------------
    # JSON APIs (Cart, Payment, Order Verification, & Test Controls)
    # ------------------------------------------------------------------

    @app.route("/api/health")
    def api_health():
        provider = settings.active_gateway
        return jsonify(
            {
                "status": "ok",
                "gateway": provider,
                "is_simulated": provider == "simulator",
                "test_endpoints_enabled": settings.enable_test_endpoints,
            }
        )

    @app.route("/api/cart", methods=["GET"])
    def api_get_cart():
        items = _get_cart_items()
        totals = calculate_cart_totals(items)
        return jsonify({"items": items, "totals": totals, "count": sum(i["quantity"] for i in items)})

    @app.route("/api/cart/add", methods=["POST"])
    def api_cart_add():
        data = request.get_json(silent=True) or request.form
        try:
            product_id = int(data.get("product_id", 0))
            quantity = int(data.get("quantity", 1))
        except (TypeError, ValueError):
            return jsonify({"error": "Invalid product_id or quantity"}), 400

        if quantity <= 0 or quantity > 20:
            return jsonify({"error": "Quantity must be between 1 and 20"}), 400

        product = db.get_product(product_id)
        if not product:
            return jsonify({"error": "Product not found"}), 404

        cart: dict[str, int] = dict(session.get("cart", {}))
        key = str(product_id)
        cart[key] = min(20, int(cart.get(key, 0)) + quantity)
        session["cart"] = cart
        session.modified = True

        items = _get_cart_items()
        totals = calculate_cart_totals(items)
        return jsonify(
            {
                "message": f"{product['name']} added to cart successfully!",
                "items": items,
                "totals": totals,
                "count": sum(i["quantity"] for i in items),
            }
        )

    @app.route("/api/cart/update", methods=["POST"])
    def api_cart_update():
        data = request.get_json(silent=True) or request.form
        try:
            product_id = int(data.get("product_id", 0))
            quantity = int(data.get("quantity", 1))
        except (TypeError, ValueError):
            return jsonify({"error": "Invalid product_id or quantity"}), 400

        cart: dict[str, int] = dict(session.get("cart", {}))
        key = str(product_id)
        if quantity <= 0:
            cart.pop(key, None)
        else:
            cart[key] = min(20, quantity)
        session["cart"] = cart
        session.modified = True

        items = _get_cart_items()
        totals = calculate_cart_totals(items)
        return jsonify({"items": items, "totals": totals, "count": sum(i["quantity"] for i in items)})

    @app.route("/api/cart/remove", methods=["POST"])
    def api_cart_remove():
        data = request.get_json(silent=True) or request.form
        try:
            product_id = int(data.get("product_id", 0))
        except (TypeError, ValueError):
            return jsonify({"error": "Invalid product_id"}), 400

        cart: dict[str, int] = dict(session.get("cart", {}))
        cart.pop(str(product_id), None)
        session["cart"] = cart
        session.modified = True

        items = _get_cart_items()
        totals = calculate_cart_totals(items)
        return jsonify({"items": items, "totals": totals, "count": sum(i["quantity"] for i in items)})

    @app.route("/api/payment/create-order", methods=["POST"])
    def api_create_payment_order():
        data = request.get_json(silent=True) or {}
        order_ref = (data.get("order_ref") or "").strip()
        if not order_ref:
            return jsonify({"error": "order_ref is required"}), 400

        order = db.get_order_by_ref(order_ref)
        if not order:
            return jsonify({"error": f"Order not found: {order_ref}"}), 404

        if order["payment_status"] == "PAID" or db.has_paid_payment(order_ref):
            return (
                jsonify(
                    {
                        "error": "DUPLICATE_PAYMENT_BLOCKED",
                        "message": f"Order {order_ref} is already PAID. Duplicate payments are not allowed.",
                    }
                ),
                409,
            )

        if "expected_total_paise" in data and data["expected_total_paise"] is not None:
            try:
                expected_total = int(data["expected_total_paise"])
            except (TypeError, ValueError):
                return jsonify({"error": "ORDER_TOTAL_MISMATCH", "message": "Invalid expected_total_paise"}), 400
            if expected_total != int(order["total_paise"]):
                return (
                    jsonify(
                        {
                            "error": "ORDER_TOTAL_MISMATCH",
                            "message": f"Expected {order['total_paise']} paise, received {expected_total} paise.",
                        }
                    ),
                    400,
                )

        payment_method = (data.get("payment_method") or order["payment_method"] or "card").strip().lower()
        provider_name, gateway = build_gateway(settings)
        gw_order = gateway.create_order(order_ref=order_ref, amount_paise=int(order["total_paise"]))

        db.attach_gateway_order(
            order_ref=order_ref,
            gateway_provider=provider_name,
            gateway_order_id=gw_order.gateway_order_id,
            payment_method=payment_method,
            amount_paise=gw_order.amount_paise,
        )

        response_payload: dict[str, Any] = {
            "order_ref": order_ref,
            "provider": provider_name,
            "is_simulated": gw_order.is_simulated,
            "gateway_order_id": gw_order.gateway_order_id,
            "amount_paise": gw_order.amount_paise,
            "currency": gw_order.currency,
        }

        if isinstance(gateway, LocalSimulatedGateway) and gw_order.attempt_id:
            db.create_simulator_session(
                attempt_id=gw_order.attempt_id,
                order_ref=order_ref,
                gateway_order_id=gw_order.gateway_order_id,
                payment_method=payment_method,
                amount_paise=gw_order.amount_paise,
            )
            response_payload["attempt_id"] = gw_order.attempt_id
            response_payload["checkout_url"] = url_for("simulator_checkout", attempt_id=gw_order.attempt_id)
        else:
            response_payload["key_id"] = gw_order.public_key
            response_payload["prefill"] = {
                "name": order["customer_name"],
                "email": order["customer_email"],
                "contact": order["customer_phone"],
            }

        return jsonify(response_payload), 201

    @app.route("/api/payment/verify", methods=["POST"])
    def api_verify_payment():
        data = request.get_json(silent=True) or {}
        order_ref = (data.get("order_ref") or "").strip()
        gateway_order_id = (data.get("gateway_order_id") or data.get("razorpay_order_id") or "").strip()
        gateway_payment_id = (data.get("gateway_payment_id") or data.get("razorpay_payment_id") or "").strip()
        signature = (data.get("signature") or data.get("razorpay_signature") or "").strip()

        order = db.get_order_by_ref(order_ref) if order_ref else db.get_order_by_gateway_order_id(gateway_order_id)
        if not order:
            return jsonify({"error": "Order not found"}), 404

        if order["payment_status"] == "PAID" or db.has_paid_payment(order["order_ref"]):
            return (
                jsonify(
                    {
                        "error": "DUPLICATE_PAYMENT_BLOCKED",
                        "message": f"Order {order['order_ref']} has already been paid.",
                    }
                ),
                409,
            )

        if not gateway_order_id or not gateway_payment_id or not signature:
            return jsonify({"error": "Missing gateway payment verification fields"}), 400

        provider_name, gateway = build_gateway(settings)
        if isinstance(gateway, RazorpayTestGateway):
            result = gateway.verify_and_fetch_payment(
                gateway_order_id=gateway_order_id,
                gateway_payment_id=gateway_payment_id,
                signature=signature,
                expected_amount_paise=int(order["total_paise"]),
            )
            updated = db.update_order_payment_state(
                order_ref=order["order_ref"],
                order_status=result.order_status,
                payment_status=result.payment_status,
                gateway_order_id=gateway_order_id,
                gateway_payment_id=result.gateway_payment_id,
                signature_verified=result.verified,
                failure_reason=result.failure_reason,
            )
            status_code = 200 if result.verified else 400
            return jsonify({"verified": result.verified, "order": updated}), status_code

        # Simulator API verification
        verified = gateway.verify_signature(gateway_order_id, gateway_payment_id, signature)
        if not verified:
            updated = db.update_order_payment_state(
                order_ref=order["order_ref"],
                order_status="FAILED",
                payment_status="FAILED",
                gateway_order_id=gateway_order_id,
                gateway_payment_id=gateway_payment_id,
                signature_verified=False,
                failure_reason="Simulated HMAC signature verification failed.",
            )
            return jsonify({"verified": False, "error": "INVALID_SIGNATURE", "order": updated}), 400

        updated = db.update_order_payment_state(
            order_ref=order["order_ref"],
            order_status="CONFIRMED",
            payment_status="PAID",
            gateway_order_id=gateway_order_id,
            gateway_payment_id=gateway_payment_id,
            signature_verified=True,
            failure_reason=None,
        )
        return jsonify({"verified": True, "order": updated}), 200

    @app.route("/api/payment/cancel", methods=["POST"])
    def api_cancel_payment():
        data = request.get_json(silent=True) or {}
        order_ref = (data.get("order_ref") or "").strip()
        reason = (data.get("reason") or "Cancelled by customer").strip()
        order = db.get_order_by_ref(order_ref)
        if not order:
            return jsonify({"error": "Order not found"}), 404
        if order["payment_status"] == "PAID":
            return jsonify({"error": "DUPLICATE_PAYMENT_BLOCKED", "message": "Cannot cancel a paid order."}), 409

        updated = db.update_order_payment_state(
            order_ref=order_ref,
            order_status="CANCELLED",
            payment_status="CANCELLED",
            failure_reason=reason,
        )
        return jsonify({"order": updated}), 200

    @app.route("/api/orders/<order_ref>/status", methods=["GET"])
    def api_order_status(order_ref: str):
        order = db.get_order_by_ref(order_ref)
        if not order:
            return jsonify({"error": "Order not found"}), 404
        return jsonify(order), 200

    @app.route("/api/test/reset", methods=["POST"])
    def api_test_reset():
        if not settings.enable_test_endpoints:
            return jsonify({"error": "Test endpoints are disabled"}), 403
        db.reset_transactional_data()
        return jsonify({"status": "reset_complete"}), 200

    return app


app = create_app()


if __name__ == "__main__":
    cfg = get_settings()
    debug_mode = os.getenv("FLASK_DEBUG", "false").lower() in {"1", "true", "yes"}
    app.run(host=cfg.app_host, port=cfg.app_port, debug=debug_mode)
