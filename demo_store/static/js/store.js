/* PayFlow Demo Store client-side helpers */

async function addToCart(productId, quantity = 1, messageTargetId = null) {
    try {
        const res = await fetch("/api/cart/add", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ product_id: productId, quantity: Number(quantity) || 1 }),
        });
        const data = await res.json();
        if (!res.ok) {
            throw new Error(data.error || "Failed to add product to cart");
        }
        const badge = document.getElementById("nav-cart-count");
        if (badge) {
            badge.textContent = String(data.count);
        }
        if (messageTargetId) {
            const target = document.getElementById(messageTargetId);
            if (target) {
                target.textContent = data.message;
                target.style.display = "block";
            }
        }
        const toast = document.getElementById("global-cart-toast");
        if (toast) {
            toast.textContent = data.message;
            toast.style.display = "block";
        }
        return data;
    } catch (err) {
        console.error(err);
        if (messageTargetId) {
            const target = document.getElementById(messageTargetId);
            if (target) {
                target.textContent = err.message;
                target.style.display = "block";
            }
        }
    }
}

async function updateCartQuantity(productId, quantity) {
    const res = await fetch("/api/cart/update", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ product_id: productId, quantity: Number(quantity) }),
    });
    if (res.ok) {
        window.location.reload();
    }
}

async function removeFromCart(productId) {
    const res = await fetch("/api/cart/remove", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ product_id: productId }),
    });
    if (res.ok) {
        window.location.reload();
    }
}
