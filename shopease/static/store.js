/* Interactive Vanilla JS storefront behaviors for ShopEase. */

(function () {
  function showToast(message, kind = "info") {
    const container = document.getElementById("toast-container");
    if (!container) return;
    const el = document.createElement("div");
    el.className = `toast toast-${kind}`;
    el.textContent = message;
    container.appendChild(el);
    setTimeout(() => {
      el.classList.add("toast-hide");
      setTimeout(() => el.remove(), 220);
    }, 3400);
  }

  function updateCartBadge(count) {
    const badge = document.getElementById("nav-cart-count");
    if (badge && typeof count === "number") {
      badge.textContent = String(count);
    }
  }

  function updateWishlistBadge(count) {
    const badge = document.getElementById("nav-wishlist-count");
    if (badge && typeof count === "number") {
      badge.textContent = String(count);
    }
  }

  async function requestJson(url, options = {}) {
    const res = await fetch(url, {
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
        ...(options.headers || {}),
      },
      ...options,
    });
    let payload = null;
    try {
      payload = await res.json();
    } catch {
      payload = null;
    }
    if (!res.ok) {
      const msg = payload?.detail || payload?.message || `Request failed (${res.status})`;
      throw new Error(msg);
    }
    return payload;
  }

  // Mobile category ribbon toggle
  const mobileBtn = document.getElementById("mobile-menu-btn");
  const ribbon = document.getElementById("category-ribbon");
  if (mobileBtn && ribbon) {
    mobileBtn.addEventListener("click", () => {
      const isOpen = ribbon.classList.toggle("open");
      mobileBtn.setAttribute("aria-expanded", isOpen ? "true" : "false");
    });
  }

  // Global delegated click actions
  document.addEventListener("click", async (event) => {
    // 1. Add to Cart on product cards
    const addBtn = event.target.closest("[data-add-cart]");
    if (addBtn) {
      const productId = Number(addBtn.getAttribute("data-add-cart"));
      addBtn.disabled = true;
      try {
        const data = await requestJson("/api/cart/items", {
          method: "POST",
          body: JSON.stringify({ product_id: productId, quantity: 1 }),
        });
        updateCartBadge(data.cart?.item_count);
        showToast(data.message || "Added to cart.", "success");
      } catch (err) {
        showToast(err.message, "error");
      } finally {
        addBtn.disabled = false;
      }
      return;
    }

    // 2. Product Details Gallery switch
    const thumbBtn = event.target.closest("[data-gallery-src]");
    if (thumbBtn) {
      const src = thumbBtn.getAttribute("data-gallery-src");
      const mainImg = document.getElementById("pdp-main-img");
      if (mainImg && src) {
        mainImg.src = src;
        document.querySelectorAll(".gallery-thumb").forEach((el) => el.classList.remove("active"));
        thumbBtn.classList.add("active");
      }
      return;
    }

    // 3. Product Details Add to Cart / Buy Now
    const pdpAdd = event.target.closest("[data-add-cart-pdp]");
    const pdpBuy = event.target.closest("[data-buy-now]");
    if (pdpAdd || pdpBuy) {
      const btn = pdpAdd || pdpBuy;
      const pid = Number(btn.getAttribute(pdpAdd ? "data-add-cart-pdp" : "data-buy-now"));
      const qtyEl = document.getElementById("pdp-qty");
      const qty = Math.max(1, Number(qtyEl?.value || 1));
      btn.disabled = true;
      try {
        const data = await requestJson("/api/cart/items", {
          method: "POST",
          body: JSON.stringify({ product_id: pid, quantity: qty }),
        });
        updateCartBadge(data.cart?.item_count);
        if (pdpBuy) {
          window.location.href = "/checkout";
          return;
        }
        showToast(data.message || "Added to cart.", "success");
      } catch (err) {
        showToast(err.message, "error");
      } finally {
        btn.disabled = false;
      }
      return;
    }

    // 4. Wishlist toggle
    const wishBtn = event.target.closest("[data-wishlist-toggle]");
    if (wishBtn) {
      const pid = Number(wishBtn.getAttribute("data-wishlist-toggle"));
      const currentlySaved = wishBtn.getAttribute("aria-pressed") === "true";
      try {
        const data = currentlySaved
          ? await requestJson(`/api/wishlist/items/${pid}`, { method: "DELETE" })
          : await requestJson("/api/wishlist/items", {
              method: "POST",
              body: JSON.stringify({ product_id: pid }),
            });
        const nextSaved = !currentlySaved;
        wishBtn.setAttribute("aria-pressed", nextSaved ? "true" : "false");
        wishBtn.classList.toggle("active", nextSaved);
        if (wishBtn.classList.contains("btn-wish")) {
          wishBtn.innerHTML = `<span aria-hidden="true">${nextSaved ? "&#9829;" : "&#9825;"}</span><span class="sr-only">${nextSaved ? "Saved" : "Wishlist"}</span>`;
        } else {
          wishBtn.innerHTML = nextSaved ? "&#9829; Saved" : "&#9825; Wishlist";
        }
        updateWishlistBadge(data.wishlist?.count);
        showToast(data.message || (nextSaved ? "Saved to wishlist." : "Removed from wishlist."), "info");
      } catch (err) {
        showToast(err.message, "error");
      }
      return;
    }

    // 5. Wishlist page Remove / Move to Cart
    const removeWishBtn = event.target.closest("[data-remove-wish]");
    if (removeWishBtn) {
      const pid = Number(removeWishBtn.getAttribute("data-remove-wish"));
      try {
        const data = await requestJson(`/api/wishlist/items/${pid}`, { method: "DELETE" });
        updateWishlistBadge(data.wishlist?.count);
        window.location.reload();
      } catch (err) {
        showToast(err.message, "error");
      }
      return;
    }

    const moveBtn = event.target.closest("[data-move-cart]");
    if (moveBtn) {
      const pid = Number(moveBtn.getAttribute("data-move-cart"));
      moveBtn.disabled = true;
      try {
        const data = await requestJson(`/api/wishlist/items/${pid}/move-to-cart`, { method: "POST" });
        updateCartBadge(data.cart?.item_count);
        updateWishlistBadge(data.wishlist?.count);
        window.location.reload();
      } catch (err) {
        showToast(err.message, "error");
        moveBtn.disabled = false;
      }
      return;
    }

    // 6. Cart quantity stepper & Remove
    const decCart = event.target.closest("[data-cart-dec]");
    const incCart = event.target.closest("[data-cart-inc]");
    const remCart = event.target.closest("[data-cart-remove]");
    if (decCart || incCart || remCart) {
      const pid = Number(
        (decCart || incCart || remCart).getAttribute(
          decCart ? "data-cart-dec" : incCart ? "data-cart-inc" : "data-cart-remove"
        )
      );
      const input = document.querySelector(`[data-cart-qty-input="${pid}"]`);
      const current = Number(input?.value || 1);
      const max = Number(input?.max || 20);
      const nextQty = remCart
        ? 0
        : decCart
        ? Math.max(0, current - 1)
        : Math.min(max, current + 1);
      try {
        await requestJson(`/api/cart/items/${pid}`, {
          method: nextQty <= 0 ? "DELETE" : "PATCH",
          body: nextQty <= 0 ? undefined : JSON.stringify({ quantity: nextQty }),
        });
        window.location.reload();
      } catch (err) {
        showToast(err.message, "error");
      }
      return;
    }

    // 7. Copy coupon code
    const copyBtn = event.target.closest("[data-copy-coupon]");
    if (copyBtn) {
      const code = copyBtn.getAttribute("data-copy-coupon") || "";
      if (navigator.clipboard && window.isSecureContext) {
        try {
          await navigator.clipboard.writeText(code);
        } catch {
          // Ignore clipboard permission denials cleanly
        }
      }
      showToast(`Coupon code '${code}' ready to apply in Cart!`, "success");
      return;
    }

    // 8. Checkout step navigation
    const stepBtn = event.target.closest("[data-goto-step]");
    if (stepBtn) {
      const targetStep = Number(stepBtn.getAttribute("data-goto-step"));
      goToCheckoutStep(targetStep);
      return;
    }

    // 9. Cancel eligible order
    const cancelBtn = event.target.closest("[data-cancel-order]");
    if (cancelBtn) {
      const orderRef = cancelBtn.getAttribute("data-cancel-order");
      if (!window.confirm(`Cancel order ${orderRef}?`)) return;
      cancelBtn.disabled = true;
      try {
        const res = await requestJson(`/api/orders/${encodeURIComponent(orderRef)}/cancel`, {
          method: "POST",
        });
        showToast(res.message || "Order cancelled.", "info");
        setTimeout(() => window.location.reload(), 500);
      } catch (err) {
        showToast(err.message, "error");
        cancelBtn.disabled = false;
      }
    }
  });

  // Cart direct quantity input change
  document.addEventListener("change", async (event) => {
    const qtyInput = event.target.closest("[data-cart-qty-input]");
    if (qtyInput) {
      const pid = Number(qtyInput.getAttribute("data-cart-qty-input"));
      const qty = Math.max(1, Math.min(Number(qtyInput.max || 20), Number(qtyInput.value || 1)));
      try {
        await requestJson(`/api/cart/items/${pid}`, {
          method: "PATCH",
          body: JSON.stringify({ quantity: qty }),
        });
        window.location.reload();
      } catch (err) {
        showToast(err.message, "error");
      }
    }
  });

  // Product detail quantity stepper buttons
  const pdpQtyInput = document.getElementById("pdp-qty");
  const pdpDec = document.getElementById("pdp-qty-dec");
  const pdpInc = document.getElementById("pdp-qty-inc");
  if (pdpQtyInput && pdpDec && pdpInc) {
    pdpDec.addEventListener("click", () => {
      const cur = Number(pdpQtyInput.value || 1);
      pdpQtyInput.value = String(Math.max(1, cur - 1));
    });
    pdpInc.addEventListener("click", () => {
      const cur = Number(pdpQtyInput.value || 1);
      const max = Number(pdpQtyInput.max || 20);
      pdpQtyInput.value = String(Math.min(max, cur + 1));
    });
  }

  // Newsletter subscription
  const newsletterForm = document.getElementById("newsletter-form");
  if (newsletterForm) {
    newsletterForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      const emailInput = document.getElementById("newsletter-email");
      const email = (emailInput?.value || "").trim();
      try {
        const data = await requestJson("/api/newsletter", {
          method: "POST",
          body: JSON.stringify({ email }),
        });
        showToast(data.message || "Subscribed!", "success");
        newsletterForm.reset();
      } catch (err) {
        showToast(err.message, "error");
      }
    });
  }

  // Multi-step checkout helpers
  function goToCheckoutStep(step) {
    const step1 = document.querySelector('[data-checkout-step="1"]');
    if (step > 1 && step1) {
      const inputs = step1.querySelectorAll("input[required]");
      for (const inp of inputs) {
        if (!inp.reportValidity()) {
          return;
        }
      }
      const preview = document.getElementById("checkout-address-preview");
      if (preview) {
        preview.replaceChildren();
        const title = document.createElement("strong");
        title.textContent = "Delivering To: ";
        const text = document.createElement("span");
        const val = (id) => (document.getElementById(id)?.value || "").trim();
        text.textContent = `${val("chk-name")} • ${val("chk-addr")}, ${val("chk-city")}, ${val("chk-state")} ${val("chk-postal")} (${val("chk-phone")})`;
        preview.append(title, text);
      }
    }

    document.querySelectorAll("[data-checkout-step]").forEach((panel) => {
      const n = Number(panel.getAttribute("data-checkout-step"));
      panel.classList.toggle("hidden", n !== step);
    });
    document.querySelectorAll("[data-step-indicator]").forEach((pill) => {
      const n = Number(pill.getAttribute("data-step-indicator"));
      pill.classList.toggle("active", n === step);
      pill.classList.toggle("done", n < step);
    });
  }

  const upiBox = document.getElementById("upi-note-box");
  if (upiBox) {
    document.querySelectorAll('input[name="payment_method"]').forEach((radio) => {
      radio.addEventListener("change", () => {
        upiBox.classList.toggle("hidden", radio.value !== "upi" || !radio.checked);
      });
    });
  }
})();
