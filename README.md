# PayFlow QA — End-to-End E-Commerce & Payment Automation Framework

PayFlow QA is an end-to-end e-commerce shopping and payment automation suite built with **Python 3.13**, **Flask**, **SQLite**, **Selenium 4 (Page Object Model)**, **Pytest**, and **pytest-html**. It simulates realistic fintech checkout, payment order creation, HMAC signature verification, 3DS OTP second-factor authentication, idempotency checks, and order integrity validation.

---

## 1. Project Overview & Architecture

The repository pairs a full-featured demo shopping application (`demo_store/`) with an independent Selenium 4 + Pytest automation framework (`automation/`).

```text
+-----------------------+        Browser (Selenium 4)        +----------------------------+
|  Pytest Test Suite    | ---------------------------------> |  Flask Demo Storefront     |
|  (Page Object Model)  |                                    |  (/, /products, /cart,     |
|                       | <--------------------------------- |   /checkout, /payment,     |
|  - Visible (--headed) |        UI Assertions + DOM         |   /order/success|failure,  |
|  - Headless (CI/CD)   |                                    |   /orders)                 |
+-----------------------+                                    +----------------------------+
           |                                                               |
           | Backend API & SQLite State Verification                       | Order + Payment
           v                                                               v
+-----------------------+                                    +----------------------------+
|  StoreApiClient       | <--------------------------------> |  SQLite Database           |
|  (/api/orders/status) |                                    |  (products, orders,        |
+-----------------------+                                    |   order_items, payments,   |
                                                             |   simulator_sessions)      |
                                                             +----------------------------+
                                                                           |
                                                                           v
                                                             +----------------------------+
                                                             |  Payment Provider Layer    |
                                                             |  - Local Simulator (3DS)   |
                                                             |  - Razorpay Test Mode SDK  |
                                                             +----------------------------+
```

### Key Architectural Highlights
- **Authoritative Server-Side Pricing:** Totals (subtotal, ₹99 shipping under ₹1,000, free shipping ≥ ₹1,000) are calculated on the backend from catalog prices in SQLite. Tampered client totals are rejected with `ORDER_TOTAL_MISMATCH` (HTTP `400`).
- **Idempotency & Duplicate Payment Protection:** Paid orders are guarded against double-charging in both UI and backend APIs (`/api/payment/create-order` and `/api/payment/verify` return HTTP `409 DUPLICATE_PAYMENT_BLOCKED`).
- **Dual-Layer Verification:** Automated tests assert both visible UI state and persisted backend state via `/api/orders/<order_ref>/status` and SQLite queries.

---

## 2. Technology Stack

| Layer | Technology |
| --- | --- |
| Language | Python 3.13 |
| Web Application & REST APIs | Flask 3.1.3 |
| Database | SQLite (`sqlite3`) |
| Frontend | HTML5, CSS3, Vanilla JavaScript |
| Browser Automation | Selenium 4.54.0 (Chrome + Selenium Manager) |
| Test Runner & Reporting | Pytest 9.2.0, `pytest-html` 4.2.0 |
| Configuration & Secrets | `python-dotenv` 1.2.4 |
| Optional Gateway Sandbox | `razorpay` 2.0.1 (Test Mode `rzp_test_*` only) |

---

## 3. Folder Structure

```text
QA-Payment-Automation/
├── demo_store/
│   ├── __init__.py
│   ├── app.py                  # Flask application factory, storefront routes & JSON APIs
│   ├── catalog.py              # Demo product catalog & authoritative pricing logic
│   ├── database.py             # SQLite schema, order/payment audit trail, simulator state
│   ├── payment_gateway.py      # Razorpay Test Mode SDK + Local Simulated Gateway
│   ├── templates/              # Responsive Jinja2 HTML pages
│   │   ├── base.html
│   │   ├── home.html
│   │   ├── products.html
│   │   ├── product_detail.html
│   │   ├── cart.html
│   │   ├── checkout.html
│   │   ├── payment.html
│   │   ├── gateway_sim.html
│   │   ├── otp_sim.html
│   │   ├── order_success.html
│   │   ├── order_failure.html
│   │   └── order_history.html
│   └── static/
│       ├── css/styles.css
│       └── js/store.js
├── automation/
│   ├── conftest.py             # CLI options, Flask server lifecycle, driver, screenshots, video, HTML hooks
│   ├── pages/                  # Page Object Model (POM) classes
│   │   ├── base_page.py
│   │   ├── home_page.py
│   │   ├── product_page.py
│   │   ├── cart_page.py
│   │   ├── checkout_page.py
│   │   ├── payment_page.py
│   │   ├── otp_page.py
│   │   └── order_confirmation_page.py
│   ├── utils/                  # Reusable framework utilities
│   │   ├── api_client.py
│   │   ├── driver_factory.py
│   │   ├── logger.py
│   │   ├── screenshot_utils.py
│   │   ├── test_data.py
│   │   ├── video_recorder.py
│   │   └── wait_utils.py
│   └── tests/                  # 12 automated Pytest scenarios
│       ├── test_shopping_journey.py
│       ├── test_payment_flows.py
│       └── test_order_integrity.py
├── config/
│   └── settings.py             # Environment & gateway configuration
├── reports/                    # Generated HTML reports & automation.log
├── screenshots/                # Failure & milestone PNG screenshots
├── recordings/                 # Execution video recordings (.avi) in visible mode
├── .env.example
├── .gitignore
├── pytest.ini
├── requirements.txt
└── README.md
```

---

## 4. Installation & Environment Configuration

### Prerequisites
- Python 3.13
- Google Chrome installed locally (Selenium 4 automatically resolves the matching ChromeDriver)

### Setup (Windows CMD)
```bat
cd /d D:\QA-Payment-Automation
venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

Key `.env` variables:
- `PAYMENT_PROVIDER`: `auto` (default), `simulator`, or `razorpay`
- `RAZORPAY_KEY_ID` / `RAZORPAY_KEY_SECRET`: Optional Razorpay Test Mode credentials (`rzp_test_*` only)
- `HEADLESS`: `true` (default) or `false`
- `RECORD_VIDEO`: `auto` (records `.avi` in headed mode), `always`, or `never`

---

## 5. Starting the Application

Run the demo store manually when exploring in a browser:
```bat
venv\Scripts\python.exe demo_store/app.py
```
Then open `http://127.0.0.1:5000` in your browser.

> Note: When running `pytest`, `automation/conftest.py` automatically launches an isolated embedded Flask server for the test session (or targets a manually running server when `--base-url` is provided).

---

## 6. Running Automated Tests (Windows CMD)

### Mode A — Visible Browser (with Video Recording)
Chrome opens visibly so you can watch the entire shopping, gateway, and OTP flow, and `.avi` execution videos are saved in `recordings/`:
```bat
venv\Scripts\pytest.exe -v --headed
```

### Mode B — Headless Browser (CI/CD Mode)
Runs Chrome without a UI window using the exact same test cases:
```bat
venv\Scripts\pytest.exe -v
```

### Generate Self-Contained HTML Report
```bat
venv\Scripts\pytest.exe -v --html=reports/report.html --self-contained-html
```

### Run Against a Specific Running Server URL
```bat
venv\Scripts\pytest.exe -v --base-url=http://127.0.0.1:5000
```

---

## 7. Payment Sandbox Configuration (Simulated vs. Razorpay Test Mode)

PayFlow QA makes an explicit distinction between local simulated payments and real Razorpay sandbox transactions:

### Option 1: Local Simulated Payment Provider (Default when no Razorpay keys are set)
- Clearly labelled in the UI (`LOCAL PAYMENT SIMULATOR — Not a real Razorpay transaction`) and recorded with `is_simulated = 1` in SQLite.
- Exercises order creation, HMAC-SHA256 signature verification, 3DS OTP authentication, and payment state transitions completely offline.
- **Test Cards:**
  - `4000000000000001` — Proceeds to OTP approval
  - `4000000000000002` — Bank decline (`FAILED`)
  - `4000000000000003` — Bank pending (`PENDING`)
- **Test UPI IDs:** `success@payflow`, `fail@payflow`, `pending@payflow`
- **Test OTPs:**
  - `123456` — Approve payment
  - `999999` — Simulate bank OTP decline (`FAILED`)
  - `777777` — Simulate pending confirmation (`PENDING`)
  - Any other 6 digits — Invalid OTP error (locks after 3 attempts)

### Option 2: Real Razorpay Test Mode
To enable actual Razorpay sandbox transactions:
1. Create a Razorpay account and switch the dashboard to **Test Mode**.
2. Generate Test API keys (`rzp_test_...` and secret).
3. Set them in `.env`:
   ```env
   PAYMENT_PROVIDER=razorpay
   RAZORPAY_KEY_ID=rzp_test_xxxxxxxxxxxxxx
   RAZORPAY_KEY_SECRET=your_test_secret_here
   ```
4. Restart the application. The backend will create orders via `razorpay.Client.order.create`, open the official `checkout.razorpay.com/v1/checkout.js` modal, verify signatures via `client.utility.verify_payment_signature`, and fetch payment status via `client.payment.fetch`.
5. Note: Live keys (`rzp_live_*`) are explicitly rejected by `config/settings.py` and `demo_store/payment_gateway.py`.

---

## 8. Covered Test Scenarios (12 Tests)

| # | Test Name | File | Coverage |
| --- | --- | --- | --- |
| 1 | `test_successful_shopping_journey` | `test_shopping_journey.py` | Search → product details → cart → checkout → card → OTP → confirmation + DB check |
| 2 | `test_successful_test_payment` | `test_payment_flows.py` | UPI test payment + OTP resend + signature verification in SQLite |
| 3 | `test_otp_authentication_failure` | `test_payment_flows.py` | Invalid OTP error messages & failure lock after 3 invalid attempts |
| 4 | `test_failed_payment` | `test_payment_flows.py` | Declined test card (`4000000000000002`) → `FAILED` status in UI & DB |
| 5 | `test_cancelled_payment` | `test_payment_flows.py` | Cancel during OTP stage → `CANCELLED` status in UI & DB |
| 6 | `test_pending_payment` | `test_payment_flows.py` | Pending test card (`4000000000000003`) → `PENDING` / `PAYMENT_PENDING` |
| 7 | `test_duplicate_payment_attempt` | `test_order_integrity.py` | UI guard + backend HTTP `409 DUPLICATE_PAYMENT_BLOCKED` on replay |
| 8 | `test_cart_quantity_verification` | `test_shopping_journey.py` | Qty updates, ₹1,000 shipping threshold, multi-item totals & removal |
| 9 | `test_incorrect_order_total` | `test_order_integrity.py` | Rejects tampered checkout & payment totals (`400 ORDER_TOTAL_MISMATCH`) |
| 10 | `test_order_confirmation_verification` | `test_order_integrity.py` | Verifies Order Ref, Transaction Ref, totals & line items against API |
| 11 | `test_payment_status_verification` | `test_order_integrity.py` | Verifies `UNPAID` → `FAILED` → retry → `PAID` state transitions |
| 12 | `test_order_history_verification` | `test_order_integrity.py` | Searches & filters placed order on `/orders` and checks status/tx ref |

---

## 9. Reports & Evidence Locations

- **HTML Reports:** `reports/report.html` (and `reports/report_headed.html` when generated)
- **Execution Logs:** `reports/automation.log` (secrets automatically redacted)
- **Screenshots:** `screenshots/` (automatic PNG capture on failures + milestone captures, embedded in `report.html`)
- **Video Recordings:** `recordings/` (`.avi` MJPEG recordings captured during visible `--headed` runs)

---

## 10. Troubleshooting & Security Limitations

- **Port 5000 already in use:** When running `pytest` without `--base-url`, `conftest.py` automatically selects a free local port if `127.0.0.1:5000` is occupied.
- **ChromeDriver issues:** Selenium 4 uses built-in Selenium Manager; ensure Google Chrome is installed and updated.
- **Security & Scope Limitations:**
  - Intended strictly for local QA, sandbox testing, and technical demonstrations.
  - `RAZORPAY_KEY_SECRET`, `FLASK_SECRET_KEY`, and `SIMULATOR_SECRET` are never passed to frontend templates/JS or written to logs.
  - Live Razorpay keys (`rzp_live_*`) are blocked by configuration validation.
  - `/api/test/reset` is a test-only endpoint controlled by `ENABLE_TEST_ENDPOINTS=true` and must be disabled outside QA environments.
