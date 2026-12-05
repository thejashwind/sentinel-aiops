"""Account, Cart, Wishlist, Checkout, and Order Management page builders for ShopEase."""

from html import escape

from app.catalog_data import COUPON_RULES
from app.ui_components import format_price, render_layout


def render_cart_page(
    cart: dict,
    *,
    user: dict | None = None,
    cart_count: int = 0,
    wishlist_count: int = 0,
) -> str:
    """Render persistent Shopping Cart page with quantities, coupon discount, and totals."""
    items = cart.get("items") or []
    coupon = cart.get("coupon") or {}
    applied_code = coupon.get("code", "") if coupon.get("valid") else ""
    coupon_msg = coupon.get("message", "")

    if not items:
        body = """
        <div class="empty-panel">
          <div class="empty-icon" aria-hidden="true">&#128722;</div>
          <h2>Your shopping cart is empty</h2>
          <p>Browse our 10 shopping categories or check today's deals to add items to your cart.</p>
          <div class="cta-center">
            <a href="/products" class="btn btn-primary">Continue Shopping</a>
            <a href="/offers" class="btn btn-outline">Explore Offers</a>
          </div>
        </div>
        """
    else:
        rows_html = []
        for it in items:
            pid = int(it["id"])
            qty = int(it["quantity"])
            max_q = max(1, min(int(it["stock"]), 20))
            orig_line = (
                f'<span class="price-orig">{format_price(it["line_mrp"])}</span>'
                if float(it["line_mrp"]) > float(it["line_total"])
                else ""
            )
            rows_html.append(
                f"""
                <article class="cart-item" data-cart-item="{pid}">
                  <a href="/product/{pid}" class="cart-thumb">
                    <img src="{escape(str(it["image_url"]))}" alt="{escape(str(it["name"]))}" />
                  </a>
                  <div class="cart-item-info">
                    <span class="product-cat">{escape(str(it["category"]))}</span>
                    <h3><a href="/product/{pid}">{escape(str(it["name"]))}</a></h3>
                    <div class="cart-unit-price">
                      Unit price: <strong>{format_price(it["price"])}</strong>
                      {f'• <span class="badge-inline">-{int(it["discount_percent"])}%</span>' if int(it["discount_percent"]) > 0 else ''}
                    </div>
                    <div class="stock-tag stock-ok">In stock: {int(it["stock"])}</div>
                  </div>
                  <div class="cart-item-controls">
                    <div class="qty-stepper">
                      <button type="button" data-cart-dec="{pid}" aria-label="Decrease quantity">&minus;</button>
                      <input type="number" value="{qty}" min="1" max="{max_q}" data-cart-qty-input="{pid}" aria-label="Quantity" />
                      <button type="button" data-cart-inc="{pid}" aria-label="Increase quantity">+</button>
                    </div>
                    <div class="cart-line-price">
                      <strong>{format_price(it["line_total"])}</strong>
                      {orig_line}
                    </div>
                    <button type="button" class="btn-link-danger" data-cart-remove="{pid}">Remove</button>
                  </div>
                </article>
                """
            )

        free_note = (
            '<div class="alert alert-success">You unlocked <strong>FREE Shipping</strong>!</div>'
            if float(cart["shipping_fee"]) == 0.0
            else f'<div class="alert alert-info">Add <strong>{format_price(cart["free_shipping_remaining"])}</strong> more for Free Shipping ($50+).</div>'
        )
        coupon_alert = ""
        if coupon_msg:
            cls = "alert-success" if coupon.get("valid") else "alert-error"
            coupon_alert = f'<div class="alert {cls}">{escape(coupon_msg)}</div>'

        quick_codes = " ".join(
            f'<a href="/cart?coupon={escape(str(c["code"]))}" class="code-pill">{escape(str(c["code"]))}</a>'
            for c in COUPON_RULES.values()
        )

        checkout_url = f"/checkout?coupon={escape(applied_code)}" if applied_code else "/checkout"

        body = f"""
        <div class="cart-layout">
          <div class="cart-items-col">
            <div class="cart-items-stack">{"".join(rows_html)}</div>
            <div class="cart-bottom-nav">
              <a href="/products" class="btn btn-outline">&larr; Continue Shopping</a>
            </div>
          </div>

          <aside class="summary-card">
            <h2>Order Summary</h2>
            {free_note}

            <form method="get" action="/cart" class="coupon-form">
              <label for="cart-coupon-input">Promo / Coupon Code</label>
              <div class="coupon-input-row">
                <input
                  id="cart-coupon-input"
                  type="text"
                  name="coupon"
                  value="{escape(applied_code or coupon.get('code', ''))}"
                  placeholder="Enter code (e.g. SHOPEASE10)"
                />
                <button type="submit" class="btn btn-secondary">Apply</button>
              </div>
              <div class="quick-coupons-row">
                <span class="muted-meta">Try:</span> {quick_codes}
              </div>
            </form>
            {coupon_alert}
            {f'<div class="mb-sm"><a href="/cart" class="reset-link">Remove applied coupon ({escape(applied_code)})</a></div>' if applied_code else ''}

            <dl class="totals-list">
              <div><dt>Original Price Subtotal</dt><dd>{format_price(cart["mrp_subtotal"])}</dd></div>
              <div class="disc-row"><dt>Product Discounts</dt><dd>-{format_price(cart["product_discount"])}</dd></div>
              <div><dt>Subtotal</dt><dd>{format_price(cart["subtotal"])}</dd></div>
              {f'<div class="disc-row"><dt>Coupon ({escape(applied_code)})</dt><dd>-{format_price(cart["coupon_discount"])}</dd></div>' if float(cart["coupon_discount"]) > 0 else ''}
              <div><dt>Shipping</dt><dd>{"FREE" if float(cart["shipping_fee"]) == 0 else format_price(cart["shipping_fee"])}</dd></div>
              <div class="final-row"><dt>Final Total</dt><dd>{format_price(cart["final_total"])}</dd></div>
            </dl>

            <div class="savings-pill">Total Savings: {format_price(cart["total_savings"])}</div>

            <a href="{checkout_url}" class="btn btn-primary btn-lg btn-block mt-md">
              Proceed to Checkout &rarr;
            </a>
          </aside>
        </div>
        """

    content = f"""
    <section class="page-banner">
      <div class="container">
        <div class="breadcrumb"><a href="/">Home</a> &rsaquo; <span>Shopping Cart</span></div>
        <h1>Shopping Cart ({int(cart.get("item_count", 0))} items)</h1>
      </div>
    </section>
    <section class="section-block">
      <div class="container">{body}</div>
    </section>
    """
    return render_layout(
        "Shopping Cart",
        content,
        active_nav="cart",
        user=user,
        cart_count=cart_count,
        wishlist_count=wishlist_count,
    )


def render_wishlist_page(
    wishlist: dict,
    *,
    user: dict | None = None,
    cart_count: int = 0,
    wishlist_count: int = 0,
) -> str:
    """Render Saved Wishlist page with Move to Cart and Remove controls."""
    items = wishlist.get("items") or []
    if not items:
        body = """
        <div class="empty-panel">
          <div class="empty-icon" aria-hidden="true">&#9825;</div>
          <h2>Your wishlist is empty</h2>
          <p>Tap the heart icon on any product to save it here for quick comparison or later checkout.</p>
          <a href="/products" class="btn btn-primary">Discover Products</a>
        </div>
        """
    else:
        cards = []
        for p in items:
            pid = int(p["id"])
            out = int(p["stock"]) <= 0
            cards.append(
                f"""
                <article class="product-card" data-wishlist-item="{pid}">
                  <div class="product-media">
                    {f'<span class="p-badge badge-sale">-{int(p["discount_percent"])}% OFF</span>' if int(p["discount_percent"]) > 0 else ''}
                    <a href="/product/{pid}" class="product-thumb-link">
                      <img src="{escape(str(p["image_url"]))}" alt="{escape(str(p["name"]))}" />
                    </a>
                  </div>
                  <div class="product-body">
                    <span class="product-cat">{escape(str(p["category"]))}</span>
                    <h3 class="product-title"><a href="/product/{pid}">{escape(str(p["name"]))}</a></h3>
                    <div class="price-row">
                      <span class="price-now">{format_price(p["price"])}</span>
                      {f'<span class="price-orig">{format_price(p["original_price"])}</span>' if float(p["original_price"]) > float(p["price"]) else ''}
                    </div>
                    <div class="stock-row">
                      <span class="stock-tag {"stock-out" if out else "stock-ok"}">{"Out of Stock" if out else "In Stock"}</span>
                    </div>
                    <div class="product-actions">
                      <button type="button" class="btn btn-primary btn-sm flex-1" data-move-cart="{pid}" {"disabled" if out else ""}>
                        {"Unavailable" if out else "Move to Cart"}
                      </button>
                      <button type="button" class="btn btn-ghost btn-sm" data-remove-wish="{pid}">
                        Remove
                      </button>
                    </div>
                  </div>
                </article>
                """
            )
        body = f'<div class="product-grid">{"".join(cards)}</div>'

    content = f"""
    <section class="page-banner">
      <div class="container">
        <div class="breadcrumb"><a href="/">Home</a> &rsaquo; <span>Wishlist</span></div>
        <h1>Saved Wishlist ({len(items)})</h1>
      </div>
    </section>
    <section class="section-block">
      <div class="container">{body}</div>
    </section>
    """
    return render_layout(
        "Wishlist",
        content,
        active_nav="wishlist",
        user=user,
        cart_count=cart_count,
        wishlist_count=wishlist_count,
    )


def render_login_page(
    *,
    message: str | None = None,
    is_error: bool = False,
    user: dict | None = None,
    cart_count: int = 0,
    wishlist_count: int = 0,
) -> str:
    """Render customer login page preserving demo credentials cleanly."""
    alert_html = ""
    if message:
        cls = "alert-error" if is_error else "alert-success"
        alert_html = f'<div class="alert {cls}">{escape(message)}</div>'

    signed_in_panel = ""
    if user:
        signed_in_panel = f"""
        <div class="alert alert-info">
          Signed in as <strong>{escape(str(user["name"]))}</strong> ({escape(str(user["email"]))}).
          <div class="mt-sm cta-inline">
            <a href="/profile" class="btn btn-primary btn-sm">Go to Profile</a>
            <a href="/orders" class="btn btn-outline btn-sm">View My Orders</a>
            <a href="/logout" class="btn btn-ghost btn-sm">Sign Out</a>
          </div>
        </div>
        """

    content = f"""
    <section class="section-block">
      <div class="container auth-shell">
        <article class="panel-card auth-card">
          <h1>Sign In to ShopEase</h1>
          <p class="section-sub">Access saved addresses, synced wishlist &amp; cart, and order history.</p>
          <div class="demo-credentials-box">
            <strong>Demo Account:</strong> <code>demo@shopease.com</code> / <code>demo123</code>
          </div>
          {alert_html}
          {signed_in_panel}
          <form method="post" action="/login">
            <div class="form-group">
              <label for="login-email">Email Address</label>
              <input id="login-email" name="email" type="email" value="demo@shopease.com" required />
            </div>
            <div class="form-group">
              <label for="login-password">Password</label>
              <input id="login-password" name="password" type="password" placeholder="Enter your password" required />
            </div>
            <button type="submit" class="btn btn-primary btn-lg btn-block">Sign In</button>
          </form>
          <p class="auth-switch">
            New to ShopEase? <a href="/register">Create a free demo account &rarr;</a>
          </p>
        </article>
      </div>
    </section>
    """
    return render_layout(
        "Login",
        content,
        active_nav="login",
        user=user,
        cart_count=cart_count,
        wishlist_count=wishlist_count,
    )


def render_register_page(
    *,
    message: str | None = None,
    is_error: bool = False,
    user: dict | None = None,
    cart_count: int = 0,
    wishlist_count: int = 0,
) -> str:
    """Render user registration page."""
    alert_html = ""
    if message:
        cls = "alert-error" if is_error else "alert-success"
        alert_html = f'<div class="alert {cls}">{escape(message)}</div>'

    content = f"""
    <section class="section-block">
      <div class="container auth-shell">
        <article class="panel-card auth-card">
          <h1>Create Your ShopEase Account</h1>
          <p class="section-sub">Register a demo customer profile persisted safely in SQLite.</p>
          {alert_html}
          <form method="post" action="/register">
            <div class="form-group">
              <label for="reg-name">Full Name</label>
              <input id="reg-name" name="name" type="text" placeholder="Jordan Lee" minlength="2" required />
            </div>
            <div class="form-group">
              <label for="reg-email">Email Address</label>
              <input id="reg-email" name="email" type="email" placeholder="jordan@example.com" required />
            </div>
            <div class="form-group">
              <label for="reg-phone">Phone Number (optional)</label>
              <input id="reg-phone" name="phone" type="text" placeholder="+1 555-0100" />
            </div>
            <div class="form-row-2">
              <div class="form-group">
                <label for="reg-password">Password (min 6 chars)</label>
                <input id="reg-password" name="password" type="password" minlength="6" required />
              </div>
              <div class="form-group">
                <label for="reg-confirm">Confirm Password</label>
                <input id="reg-confirm" name="confirm_password" type="password" minlength="6" required />
              </div>
            </div>
            <button type="submit" class="btn btn-primary btn-lg btn-block">Create Account</button>
          </form>
          <p class="auth-switch">
            Already have an account? <a href="/login">Sign in here &rarr;</a>
          </p>
        </article>
      </div>
    </section>
    """
    return render_layout(
        "Create Account",
        content,
        active_nav="login",
        user=user,
        cart_count=cart_count,
        wishlist_count=wishlist_count,
    )


def render_profile_page(
    user: dict,
    *,
    message: str | None = None,
    is_error: bool = False,
    cart_count: int = 0,
    wishlist_count: int = 0,
) -> str:
    """Render logged-in customer profile and saved delivery address form."""
    alert_html = ""
    if message:
        cls = "alert-error" if is_error else "alert-success"
        alert_html = f'<div class="alert {cls}">{escape(message)}</div>'

    content = f"""
    <section class="page-banner">
      <div class="container">
        <div class="breadcrumb"><a href="/">Home</a> &rsaquo; <span>My Account</span></div>
        <h1>Welcome, {escape(str(user["name"]))}</h1>
        <p>{escape(str(user["email"]))}</p>
      </div>
    </section>

    <section class="section-block">
      <div class="container profile-layout">
        <aside class="panel-card profile-nav-card">
          <h3>Account Shortcuts</h3>
          <div class="help-nav">
            <a href="/orders" class="help-nav-link">My Orders</a>
            <a href="/wishlist" class="help-nav-link">Saved Wishlist ({int(wishlist_count)})</a>
            <a href="/cart" class="help-nav-link">Shopping Cart ({int(cart_count)})</a>
            <a href="/offers" class="help-nav-link">Offers &amp; Coupons</a>
          </div>
          <form method="post" action="/logout" class="mt-md">
            <button type="submit" class="btn btn-outline btn-block">Sign Out</button>
          </form>
        </aside>

        <article class="panel-card">
          <h2>Profile &amp; Default Delivery Address</h2>
          <p class="section-sub">Saved address details pre-fill Step 1 of Demo Checkout.</p>
          {alert_html}
          <form method="post" action="/profile">
            <div class="form-row-2">
              <div class="form-group">
                <label for="prof-name">Full Name</label>
                <input id="prof-name" name="name" type="text" value="{escape(str(user.get("name", "")))}" required />
              </div>
              <div class="form-group">
                <label for="prof-phone">Phone Number</label>
                <input id="prof-phone" name="phone" type="text" value="{escape(str(user.get("phone", "")))}" placeholder="+1 555-0194" />
              </div>
            </div>
            <div class="form-group">
              <label for="prof-addr">Street Address</label>
              <input id="prof-addr" name="default_address" type="text" value="{escape(str(user.get("default_address", "")))}" placeholder="742 Evergreen Cloud Way" />
            </div>
            <div class="form-row-3">
              <div class="form-group">
                <label for="prof-city">City</label>
                <input id="prof-city" name="city" type="text" value="{escape(str(user.get("city", "")))}" placeholder="Austin" />
              </div>
              <div class="form-group">
                <label for="prof-state">State / Region</label>
                <input id="prof-state" name="state" type="text" value="{escape(str(user.get("state", "")))}" placeholder="TX" />
              </div>
              <div class="form-group">
                <label for="prof-zip">Postal Code</label>
                <input id="prof-zip" name="postal_code" type="text" value="{escape(str(user.get("postal_code", "")))}" placeholder="78701" />
              </div>
            </div>
            <button type="submit" class="btn btn-primary">Save Profile Details</button>
          </form>
        </article>
      </div>
    </section>
    """
    return render_layout(
        "My Profile",
        content,
        active_nav="profile",
        user=user,
        cart_count=cart_count,
        wishlist_count=wishlist_count,
    )


def render_checkout_page(
    cart: dict,
    *,
    user: dict | None = None,
    confirmed_order: dict | None = None,
    error_message: str = "",
    cart_count: int = 0,
    wishlist_count: int = 0,
) -> str:
    """Render 3-step Demo Checkout or Order Confirmation screen."""
    if confirmed_order:
        items_list = "".join(
            f"""
            <div class="confirm-item-row">
              <span>{escape(str(it["product_name"]))} &times; {int(it["quantity"])}</span>
              <strong>{format_price(it["line_total"])}</strong>
            </div>
            """
            for it in confirmed_order["items"]
        )
        addr = confirmed_order["shipping_address"]
        content = f"""
        <section class="section-block">
          <div class="container checkout-confirm-wrap">
            <article class="panel-card confirm-card">
              <span class="confirm-check" aria-hidden="true">&#10003;</span>
              <span class="eyebrow">DEMO ORDER CONFIRMED</span>
              <h1>Thank you! Your order is confirmed.</h1>
              <p class="section-sub">
                Order ID: <strong>{escape(str(confirmed_order["order_number"]))}</strong> •
                Status: <strong>{escape(str(confirmed_order["status"]))}</strong>
              </p>
              <div class="demo-notice">
                This was a <strong>simulated demo checkout</strong>. No real payment was charged.
              </div>
              <div class="confirm-details-grid">
                <div>
                  <h4>Delivery To</h4>
                  <p>{escape(str(addr.get("full_name", "")))}<br/>
                  {escape(str(addr.get("address", "")))}<br/>
                  {escape(str(addr.get("city", "")))}, {escape(str(addr.get("state", "")))} {escape(str(addr.get("postal_code", "")))}</p>
                </div>
                <div>
                  <h4>Demo Payment Method</h4>
                  <p>{escape(str(confirmed_order["payment_summary"]))}</p>
                  <h4>Total Amount</h4>
                  <p class="confirm-total">{format_price(confirmed_order["total_amount"])}</p>
                </div>
              </div>
              <div class="confirm-items-box">
                <h4>Items Ordered</h4>
                {items_list}
              </div>
              <div class="cta-center mt-lg">
                <a href="/orders/{escape(str(confirmed_order["order_number"]))}" class="btn btn-primary">View Order Details</a>
                <a href="/orders" class="btn btn-outline">Go to My Orders</a>
                <a href="/products" class="btn btn-ghost">Continue Shopping</a>
              </div>
            </article>
          </div>
        </section>
        """
        return render_layout(
            "Order Confirmed",
            content,
            active_nav="orders",
            user=user,
            cart_count=cart_count,
            wishlist_count=wishlist_count,
        )

    items = cart.get("items") or []
    coupon = cart.get("coupon") or {}
    applied_code = coupon.get("code", "") if coupon.get("valid") else ""

    if not items:
        content = """
        <section class="section-block">
          <div class="container">
            <div class="empty-panel">
              <h2>Your cart is empty</h2>
              <p>Add at least one item before proceeding to demo checkout.</p>
              <a href="/products" class="btn btn-primary">Shop Products</a>
            </div>
          </div>
        </section>
        """
        return render_layout(
            "Checkout",
            content,
            active_nav="cart",
            user=user,
            cart_count=cart_count,
            wishlist_count=wishlist_count,
        )

    full_name = str((user or {}).get("name") or "")
    email = str((user or {}).get("email") or "")
    phone = str((user or {}).get("phone") or "")
    address = str((user or {}).get("default_address") or "")
    city = str((user or {}).get("city") or "")
    state = str((user or {}).get("state") or "")
    postal_code = str((user or {}).get("postal_code") or "")

    summary_rows = "".join(
        f"""
        <div class="checkout-item-mini">
          <img src="{escape(str(it["image_url"]))}" alt="{escape(str(it["name"]))}" />
          <div>
            <strong>{escape(str(it["name"]))}</strong>
            <span>Qty: {int(it["quantity"])} &times; {format_price(it["price"])}</span>
          </div>
          <strong>{format_price(it["line_total"])}</strong>
        </div>
        """
        for it in items
    )

    content = f"""
    <section class="page-banner">
      <div class="container">
        <div class="breadcrumb"><a href="/cart">Cart</a> &rsaquo; <span>Demo Checkout</span></div>
        <h1>Multi-Step Demo Checkout</h1>
        <p>Demo simulation only &mdash; do not enter real financial card numbers or real payment credentials.</p>
      </div>
    </section>

    <section class="section-block">
      <div class="container">
        <div class="stepper-bar" id="checkout-stepper">
          <div class="step-pill active" data-step-indicator="1"><span>1</span> Delivery Address</div>
          <div class="step-pill" data-step-indicator="2"><span>2</span> Order Summary</div>
          <div class="step-pill" data-step-indicator="3"><span>3</span> Demo Payment</div>
        </div>

        {f'<div class="alert alert-error">{escape(error_message)}</div>' if error_message else ''}

        <div class="cart-layout mt-md">
          <form id="checkout-form" method="post" action="/checkout" class="checkout-steps-col">
            <input type="hidden" name="coupon_code" id="checkout-coupon-hidden" value="{escape(applied_code)}" />

            <!-- STEP 1: DELIVERY ADDRESS -->
            <section class="panel-card checkout-step-panel" data-checkout-step="1">
              <h2>Step 1: Delivery Address</h2>
              <p class="section-sub">Tell us where this demo order should be delivered.</p>
              <div class="form-row-2">
                <div class="form-group">
                  <label for="chk-name">Full Name</label>
                  <input id="chk-name" name="full_name" type="text" value="{escape(full_name)}" placeholder="Alex Demo" required />
                </div>
                <div class="form-group">
                  <label for="chk-email">Email Address</label>
                  <input id="chk-email" name="email" type="email" value="{escape(email)}" placeholder="you@example.com" required />
                </div>
              </div>
              <div class="form-row-2">
                <div class="form-group">
                  <label for="chk-phone">Phone Number</label>
                  <input id="chk-phone" name="phone" type="text" value="{escape(phone)}" placeholder="+1 555-0194" required />
                </div>
                <div class="form-group">
                  <label for="chk-postal">Postal / ZIP Code</label>
                  <input id="chk-postal" name="postal_code" type="text" value="{escape(postal_code)}" placeholder="78701" required />
                </div>
              </div>
              <div class="form-group">
                <label for="chk-addr">Street Address</label>
                <input id="chk-addr" name="address" type="text" value="{escape(address)}" placeholder="742 Evergreen Cloud Way" required />
              </div>
              <div class="form-row-2">
                <div class="form-group">
                  <label for="chk-city">City</label>
                  <input id="chk-city" name="city" type="text" value="{escape(city)}" placeholder="Austin" required />
                </div>
                <div class="form-group">
                  <label for="chk-state">State / Province</label>
                  <input id="chk-state" name="state" type="text" value="{escape(state)}" placeholder="TX" required />
                </div>
              </div>
              <div class="step-nav-row">
                <a href="/cart" class="btn btn-ghost">&larr; Back to Cart</a>
                <button type="button" class="btn btn-primary" data-goto-step="2">Continue to Order Summary &rarr;</button>
              </div>
            </section>

            <!-- STEP 2: ORDER SUMMARY -->
            <section class="panel-card checkout-step-panel hidden" data-checkout-step="2">
              <h2>Step 2: Review Order Summary</h2>
              <p class="section-sub">Verify your items, quantities, and delivery details before payment.</p>
              <div id="checkout-address-preview" class="info-box mb-md"></div>
              <div class="checkout-items-list">{summary_rows}</div>
              <div class="step-nav-row mt-md">
                <button type="button" class="btn btn-ghost" data-goto-step="1">&larr; Edit Address</button>
                <button type="button" class="btn btn-primary" data-goto-step="3">Continue to Payment &rarr;</button>
              </div>
            </section>

            <!-- STEP 3: DEMO PAYMENT -->
            <section class="panel-card checkout-step-panel hidden" data-checkout-step="3">
              <h2>Step 3: Select Demo Payment Method</h2>
              <div class="demo-notice mb-md">
                <strong>Demo Notice:</strong> Simulated payment methods only. Do not enter real bank or card numbers.
              </div>
              <div class="payment-options">
                <label class="payment-option">
                  <input type="radio" name="payment_method" value="cod" checked />
                  <div>
                    <strong>Cash on Delivery (Demo)</strong>
                    <span>Pay in cash when your simulated package arrives.</span>
                  </div>
                </label>
                <label class="payment-option">
                  <input type="radio" name="payment_method" value="upi" />
                  <div>
                    <strong>Demo UPI Wallet</strong>
                    <span>Instant simulated UPI authorization (sample handle: <code>demo@upi</code>).</span>
                  </div>
                </label>
                <label class="payment-option">
                  <input type="radio" name="payment_method" value="card" />
                  <div>
                    <strong>Demo Virtual Card</strong>
                    <span>Simulates approved test card <code>Virtual Visa **** 4242</code> &mdash; no CVV collected.</span>
                  </div>
                </label>
              </div>

              <div id="upi-note-box" class="form-group mt-sm hidden">
                <label for="payment-note">Simulated UPI Handle (Demo Only)</label>
                <input id="payment-note" name="payment_note" type="text" value="demo@upi" placeholder="demo@upi" />
              </div>

              <div class="step-nav-row mt-lg">
                <button type="button" class="btn btn-ghost" data-goto-step="2">&larr; Back to Summary</button>
                <button type="submit" class="btn btn-primary btn-lg">Place Demo Order ({format_price(cart["final_total"])})</button>
              </div>
            </section>
          </form>

          <aside class="summary-card">
            <h3>Price Breakdown</h3>
            <dl class="totals-list">
              <div><dt>Items Subtotal</dt><dd>{format_price(cart["subtotal"])}</dd></div>
              <div class="disc-row"><dt>Built-in Savings</dt><dd>-{format_price(cart["product_discount"])}</dd></div>
              {f'<div class="disc-row"><dt>Coupon ({escape(applied_code)})</dt><dd>-{format_price(cart["coupon_discount"])}</dd></div>' if float(cart["coupon_discount"]) > 0 else ''}
              <div><dt>Shipping</dt><dd>{"FREE" if float(cart["shipping_fee"]) == 0 else format_price(cart["shipping_fee"])}</dd></div>
              <div class="final-row"><dt>Amount Payable (Demo)</dt><dd>{format_price(cart["final_total"])}</dd></div>
            </dl>
          </aside>
        </div>
      </div>
    </section>
    """
    return render_layout(
        "Demo Checkout",
        content,
        active_nav="cart",
        user=user,
        cart_count=cart_count,
        wishlist_count=wishlist_count,
    )


def render_orders_page(
    orders: list[dict],
    *,
    user: dict | None = None,
    notice: str = "",
    cart_count: int = 0,
    wishlist_count: int = 0,
) -> str:
    """Render My Orders page clearly distinguishing sample demo orders vs placed orders."""
    if not orders:
        body = """
        <div class="empty-panel">
          <h2>No orders yet</h2>
          <p>Place an item through our multi-step Demo Checkout—or sign in with <code>demo@shopease.com</code> to view sample demo order history.</p>
          <div class="cta-center">
            <a href="/products" class="btn btn-primary">Start Shopping</a>
            <a href="/login" class="btn btn-outline">Sign In as Demo User</a>
          </div>
        </div>
        """
    else:
        cards = []
        for ord_item in orders:
            sample_badge = (
                '<span class="sample-badge">Sample Demo Order</span>'
                if ord_item["is_sample"]
                else '<span class="real-badge">Placed Checkout Order</span>'
            )
            status = str(ord_item["status"])
            status_cls = (
                "stock-ok"
                if status in ("Delivered", "Confirmed")
                else "stock-low"
                if status in ("Placed", "Processing")
                else "stock-out"
            )
            item_names = ", ".join(
                f'{escape(str(i["product_name"]))} (&times;{int(i["quantity"])})'
                for i in ord_item["items"]
            )
            cancel_btn = (
                f'<button type="button" class="btn btn-danger-outline btn-sm" data-cancel-order="{escape(str(ord_item["order_number"]))}">Cancel Order</button>'
                if ord_item["can_cancel"]
                else ""
            )
            cards.append(
                f"""
                <article class="order-card" data-order-number="{escape(str(ord_item["order_number"]))}">
                  <div class="order-card-head">
                    <div>
                      <strong>{escape(str(ord_item["order_number"]))}</strong>
                      {sample_badge}
                      <div class="muted-meta">Placed: {escape(str(ord_item["created_at"])[:10])} • Payment: {escape(str(ord_item["payment_summary"]))}</div>
                    </div>
                    <span class="stock-tag {status_cls}">{escape(status)}</span>
                  </div>
                  <div class="order-card-body">
                    <div>
                      <span class="muted-meta">Products Purchased:</span>
                      <p>{item_names}</p>
                    </div>
                    <div class="order-total-col">
                      <span class="muted-meta">Total Amount</span>
                      <strong class="order-total">{format_price(ord_item["total_amount"])}</strong>
                    </div>
                  </div>
                  <div class="order-card-actions">
                    <a href="/orders/{escape(str(ord_item["order_number"]))}" class="btn btn-primary btn-sm">View Order Details</a>
                    {cancel_btn}
                  </div>
                </article>
                """
            )
        body = f'<div class="orders-stack">{"".join(cards)}</div>'

    content = f"""
    <section class="page-banner">
      <div class="container">
        <div class="breadcrumb"><a href="/">Home</a> &rsaquo; <span>My Orders</span></div>
        <h1>My Orders</h1>
        <p>Track placed checkout orders alongside clearly marked demo sample records.</p>
      </div>
    </section>
    <section class="section-block">
      <div class="container">
        {f'<div class="alert alert-info mb-md">{escape(notice)}</div>' if notice else ''}
        {body}
      </div>
    </section>
    """
    return render_layout(
        "My Orders",
        content,
        active_nav="orders",
        user=user,
        cart_count=cart_count,
        wishlist_count=wishlist_count,
    )


def render_order_detail_page(
    order: dict,
    *,
    user: dict | None = None,
    cart_count: int = 0,
    wishlist_count: int = 0,
) -> str:
    """Render full order breakdown page with cancel action where eligible."""
    addr = order["shipping_address"]
    items_rows = "".join(
        f"""
        <tr>
          <td>
            <div class="order-prod-cell">
              <img src="{escape(str(it["image_url"]))}" alt="{escape(str(it["product_name"]))}" />
              <div>
                <a href="/product/{int(it["product_id"])}"><strong>{escape(str(it["product_name"]))}</strong></a>
                <div class="muted-meta">{escape(str(it["category"]))}</div>
              </div>
            </div>
          </td>
          <td>{format_price(it["unit_price"])}</td>
          <td>{int(it["quantity"])}</td>
          <td><strong>{format_price(it["line_total"])}</strong></td>
        </tr>
        """
        for it in order["items"]
    )
    sample_badge = (
        '<span class="sample-badge">Sample Demo Order</span>'
        if order["is_sample"]
        else '<span class="real-badge">Placed Checkout Order</span>'
    )
    cancel_btn = (
        f'<button type="button" class="btn btn-danger-outline" data-cancel-order="{escape(str(order["order_number"]))}">Cancel Order</button>'
        if order["can_cancel"]
        else ""
    )

    content = f"""
    <section class="page-banner">
      <div class="container">
        <div class="breadcrumb"><a href="/orders">My Orders</a> &rsaquo; <span>{escape(str(order["order_number"]))}</span></div>
        <h1>Order {escape(str(order["order_number"]))} {sample_badge}</h1>
        <p>Placed on {escape(str(order["created_at"])[:10])} • Current status: <strong>{escape(str(order["status"]))}</strong></p>
      </div>
    </section>

    <section class="section-block">
      <div class="container">
        <div class="order-detail-grid">
          <div class="panel-card">
            <h2>Items Purchased</h2>
            <div class="table-wrap">
              <table class="order-table">
                <thead><tr><th>Product</th><th>Price</th><th>Qty</th><th>Total</th></tr></thead>
                <tbody>{items_rows}</tbody>
              </table>
            </div>
            <div class="step-nav-row mt-md">
              <a href="/orders" class="btn btn-outline">&larr; Back to My Orders</a>
              {cancel_btn}
            </div>
          </div>

          <aside class="summary-card">
            <h3>Order Summary</h3>
            <dl class="totals-list">
              <div><dt>Subtotal</dt><dd>{format_price(order["subtotal"])}</dd></div>
              {f'<div class="disc-row"><dt>Coupon ({escape(str(order["coupon_code"]))})</dt><dd>-{format_price(order["coupon_discount"])}</dd></div>' if float(order["coupon_discount"]) > 0 else ''}
              <div><dt>Shipping</dt><dd>{"FREE" if float(order["shipping_fee"]) == 0 else format_price(order["shipping_fee"])}</dd></div>
              <div class="final-row"><dt>Total Paid (Demo)</dt><dd>{format_price(order["total_amount"])}</dd></div>
            </dl>
            <div class="mt-md">
              <h4>Shipping Address</h4>
              <p class="muted-meta">
                {escape(str(addr.get("full_name", "")))}<br/>
                {escape(str(addr.get("address", "")))}<br/>
                {escape(str(addr.get("city", "")))}, {escape(str(addr.get("state", "")))} {escape(str(addr.get("postal_code", "")))}<br/>
                {escape(str(addr.get("phone", "")))}
              </p>
              <h4 class="mt-sm">Payment</h4>
              <p class="muted-meta">{escape(str(order["payment_summary"]))}</p>
            </div>
          </aside>
        </div>
      </div>
    </section>
    """
    return render_layout(
        f"Order {order['order_number']}",
        content,
        active_nav="orders",
        user=user,
        cart_count=cart_count,
        wishlist_count=wishlist_count,
    )
