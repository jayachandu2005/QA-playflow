"""Product catalog and pricing calculations for PayFlow Demo Store."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Product:
    id: int
    sku: str
    name: str
    category: str
    price_paise: int
    stock: int
    badge: str
    description: str
    specs: tuple[str, ...]

    @property
    def price_rupees(self) -> float:
        return self.price_paise / 100.0

    @property
    def formatted_price(self) -> str:
        rupees = self.price_paise // 100
        return f"₹{rupees:,}"


PRODUCTS: list[Product] = [
    Product(
        id=1,
        sku="PF-AUD-001",
        name="Wireless Headphones",
        category="Audio",
        price_paise=199900,
        stock=25,
        badge="Bestseller",
        description=(
            "Studio-grade wireless over-ear headphones with active noise cancellation, "
            "40-hour battery life, and low-latency Bluetooth 5.3."
        ),
        specs=("Active Noise Cancellation", "40h Battery Life", "USB-C Fast Charge", "Bluetooth 5.3"),
    ),
    Product(
        id=2,
        sku="PF-KEY-002",
        name="Mechanical Gaming Keyboard",
        category="Peripherals",
        price_paise=349900,
        stock=18,
        badge="Popular",
        description=(
            "Compact 75% hot-swappable mechanical keyboard with tactile switches, "
            "PBT keycaps, and per-key white backlighting."
        ),
        specs=("Hot-Swappable Switches", "PBT Double-Shot Keycaps", "USB-C Detachable", "N-Key Rollover"),
    ),
    Product(
        id=3,
        sku="PF-ACC-003",
        name="USB-C Multiport Hub",
        category="Accessories",
        price_paise=149900,
        stock=30,
        badge="Work Essential",
        description=(
            "7-in-1 aluminum USB-C hub featuring 4K HDMI output, 100W PD pass-through "
            "charging, Gigabit Ethernet, and dual USB 3.2 ports."
        ),
        specs=("4K@60Hz HDMI", "100W Power Delivery", "Gigabit Ethernet", "SD/TF Card Reader"),
    ),
    Product(
        id=4,
        sku="PF-WTH-004",
        name="Smart Fitness Watch",
        category="Wearables",
        price_paise=499900,
        stock=15,
        badge="New",
        description=(
            "AMOLED smartwatch with continuous heart-rate monitoring, built-in GPS, "
            "5ATM water resistance, and 10-day battery endurance."
        ),
        specs=("1.43\" AMOLED Display", "Built-in GPS", "5ATM Waterproof", "10-Day Battery"),
    ),
    Product(
        id=5,
        sku="PF-MSE-005",
        name="Ergonomic Wireless Mouse",
        category="Peripherals",
        price_paise=89900,
        stock=40,
        badge="Value Pick",
        description=(
            "Sculpted wireless mouse with silent switches, adjustable 4000 DPI optical "
            "sensor, and dual-mode Bluetooth/2.4GHz connectivity."
        ),
        specs=("4000 DPI Sensor", "Silent Clicks", "Dual Wireless Mode", "Rechargeable Battery"),
    ),
    Product(
        id=6,
        sku="PF-CAM-006",
        name="4K Ultra HD Webcam",
        category="Video",
        price_paise=299900,
        stock=12,
        badge="Pro",
        description=(
            "Sharp 4K streaming webcam with dual beamforming microphones, auto low-light "
            "correction, and built-in privacy shutter."
        ),
        specs=("4K 30fps / 1080p 60fps", "Dual Noise-Cancel Mics", "Privacy Cover", "Auto Focus"),
    ),
    Product(
        id=7,
        sku="PF-STR-007",
        name="Portable NVMe SSD 1TB",
        category="Storage",
        price_paise=649900,
        stock=10,
        badge="High Speed",
        description=(
            "Pocket-sized 1TB NVMe solid-state drive delivering up to 1050 MB/s read "
            "speeds with shock-resistant aluminum casing."
        ),
        specs=("1TB Capacity", "1050 MB/s Read Speed", "USB 3.2 Gen 2", "IP55 Dust/Splash Rated"),
    ),
    Product(
        id=8,
        sku="PF-STD-008",
        name="Aluminum Laptop Stand",
        category="Accessories",
        price_paise=79900,
        stock=35,
        badge="Ergonomic",
        description=(
            "Foldable anodized aluminum laptop riser with 6 angle adjustments and "
            "non-slip silicone pads for improved posture and airflow."
        ),
        specs=("6 Height Angles", "Fits 11\"–17\" Laptops", "Foldable Design", "Silicone Grip Pads"),
    ),
]

FREE_SHIPPING_THRESHOLD_PAISE = 100000  # ₹1,000
FLAT_SHIPPING_FEE_PAISE = 9900          # ₹99


def format_inr(paise: int) -> str:
    """Format an integer amount in paise as Indian Rupees."""
    rupees = paise / 100.0
    if paise % 100 == 0:
        return f"₹{int(rupees):,}"
    return f"₹{rupees:,.2f}"


def calculate_cart_totals(cart_items: list[dict]) -> dict[str, int | str]:
    """Compute authoritative subtotal, shipping, and total in paise from cart items."""
    subtotal_paise = sum(int(item["price_paise"]) * int(item["quantity"]) for item in cart_items)
    if subtotal_paise == 0:
        shipping_paise = 0
    elif subtotal_paise >= FREE_SHIPPING_THRESHOLD_PAISE:
        shipping_paise = 0
    else:
        shipping_paise = FLAT_SHIPPING_FEE_PAISE
    total_paise = subtotal_paise + shipping_paise
    return {
        "subtotal_paise": subtotal_paise,
        "shipping_paise": shipping_paise,
        "tax_paise": 0,
        "total_paise": total_paise,
        "subtotal_formatted": format_inr(subtotal_paise),
        "shipping_formatted": "Free" if shipping_paise == 0 and subtotal_paise > 0 else format_inr(shipping_paise),
        "total_formatted": format_inr(total_paise),
    }
