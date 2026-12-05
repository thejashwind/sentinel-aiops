"""Shared UI layout, navigation, footer, and product card components for ShopEase."""

from html import escape

from app.catalog_data import CATEGORIES

HELP_LINKS = [
    ("about", "/about", "About ShopEase"),
    ("contact", "/contact", "Contact Us"),
    ("faq", "/faq", "FAQs"),
    ("shipping", "/shipping", "Shipping Information"),
    ("returns", "/returns", "Return & Refund Policy"),
    ("privacy", "/privacy", "Privacy Policy"),
    ("terms", "/terms", "Terms & Conditions"),
]


def format_price(value: float) -> str:
    """Format currency values cleanly."""
    return f"${float(value):,.2f}"


def render_stars(rating: float) -> str:
    """Render accessible star rating text and visual stars."""
    full = int(round(max(0.0, min(5.0, float(rating)))))
    stars = ("&#9733;" * full) + ("&#9734;" * (5 - full))
    return f'<span class="stars" aria-label="Rated {rating:.1f} out of 5">{stars}</span>'


def render_product_card(product: dict, wishlist_ids: set[int] | None = None) -> str:
    """Render an e-commerce product card with image, pricing, discount, rating, stock, and CTAs."""
    pid = int(product["id"])
    in_wishlist = bool(wishlist_ids and pid in wishlist_ids)
    stock = int(product["stock"])
    disc = int(product["discount_percent"])
    out_of_stock = stock <= 0

    badge_html = ""
    if out_of_stock:
        badge_html = '<span class="p-badge badge-dark">Out of Stock</span>'
    elif disc > 0:
        badge_html = f'<span class="p-badge badge-sale">-{disc}% OFF</span>'
    elif product.get("is_new_arrival"):
        badge_html = '<span class="p-badge badge-new">New</span>'

    if out_of_stock:
        stock_html = '<span class="stock-tag stock-out">Currently Unavailable</span>'
    elif stock <= 8:
        stock_html = f'<span class="stock-tag stock-low">Only {stock} left</span>'
    else:
        stock_html = '<span class="stock-tag stock-ok">In Stock</span>'

    orig_html = (
        f'<span class="price-orig">{format_price(product["original_price"])}</span>'
        if float(product["original_price"]) > float(product["price"])
        else ""
    )

    wish_label = "Saved" if in_wishlist else "Wishlist"
    wish_cls = "btn-wish active" if in_wishlist else "btn-wish"

    return f"""
    <article class="product-card" data-product-id="{pid}">
      <div class="product-media">
        {badge_html}
        <button
          type="button"
          class="{wish_cls}"
          data-wishlist-toggle="{pid}"
          aria-pressed="{"true" if in_wishlist else "false"}"
          title="{wish_label}"
        >
          <span aria-hidden="true">{"&#9829;" if in_wishlist else "&#9825;"}</span>
          <span class="sr-only">{wish_label}</span>
        </button>
        <a href="/product/{pid}" class="product-thumb-link">
          <img src="{escape(str(product["image_url"]))}" alt="{escape(str(product["name"]))}" loading="lazy" />
        </a>
      </div>

      <div class="product-body">
        <div class="product-meta-row">
          <a href="/category/{escape(str(product["category_slug"]))}" class="product-cat">
            {escape(str(product["category"]))}
          </a>
          <span class="product-brand">{escape(str(product.get("brand", "ShopEase")))}</span>
        </div>

        <h3 class="product-title">
          <a href="/product/{pid}">{escape(str(product["name"]))}</a>
        </h3>

        <div class="rating-row">
          {render_stars(float(product["rating"]))}
          <span class="rating-num">{float(product["rating"]):.1f}</span>
          <span class="review-count">({int(product["review_count"])})</span>
        </div>

        <div class="price-row">
          <span class="price-now">{format_price(product["price"])}</span>
          {orig_html}
        </div>

        <div class="stock-row">{stock_html}</div>

        <div class="product-actions">
          <button
            type="button"
            class="btn btn-primary btn-sm flex-1"
            data-add-cart="{pid}"
            {"disabled" if out_of_stock else ""}
          >
            {"Out of Stock" if out_of_stock else "Add to Cart"}
          </button>
          <a href="/product/{pid}" class="btn btn-ghost btn-sm">View Details</a>
        </div>
      </div>
    </article>
    """


def render_layout(
    title: str,
    content_html: str,
    *,
    active_nav: str = "",
    active_category: str = "",
    search_query: str = "",
    user: dict | None = None,
    cart_count: int = 0,
    wishlist_count: int = 0,
    extra_scripts: str = "",
) -> str:
    """Wrap storefront page content inside a modern, responsive navigation + footer shell."""
    category_links = "".join(
        f'<a href="/category/{escape(c["slug"])}" class="cat-link {"active" if active_category == c["slug"] else ""}">{escape(c["name"])}</a>'
        for c in CATEGORIES
    )
    dropdown_categories = "".join(
        f'<a href="/category/{escape(c["slug"])}">{escape(c["name"])}</a>'
        for c in CATEGORIES
    )

    if user:
        first_name = escape(str(user["name"]).split()[0])
        account_html = f"""
        <div class="account-menu">
          <a href="/profile" class="nav-action {"active" if active_nav == "profile" else ""}" title="Account Profile">
            <span class="action-icon" aria-hidden="true">&#128100;</span>
            <span>{first_name}</span>
          </a>
        </div>
        """
    else:
        account_html = f"""
        <a href="/login" class="nav-action {"active" if active_nav == "login" else ""}">
          <span class="action-icon" aria-hidden="true">&#128100;</span>
          <span>Login</span>
        </a>
        """

    help_footer = "".join(
        f'<li><a href="{href}">{escape(label)}</a></li>'
        for _, href, label in HELP_LINKS
    )
    cat_footer_a = "".join(
        f'<li><a href="/category/{escape(c["slug"])}">{escape(c["name"])}</a></li>'
        for c in CATEGORIES[:5]
    )
    cat_footer_b = "".join(
        f'<li><a href="/category/{escape(c["slug"])}">{escape(c["name"])}</a></li>'
        for c in CATEGORIES[5:]
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{escape(title)} — ShopEase</title>
  <link rel="stylesheet" href="/static/styles.css?v=20261206" />
</head>
<body>
  <div class="promo-strip">
    <div class="container promo-inner">
      <span>Free standard shipping on orders over <strong>$50</strong> • Use code <strong>SHOPEASE10</strong> for 10% off</span>
      <div class="promo-links">
        <a href="/offers">Deals &amp; Coupons</a>
        <a href="/faq">Help &amp; FAQs</a>
        <a href="/simulator">System Status</a>
      </div>
    </div>
  </div>

  <header class="site-header">
    <div class="container header-main">
      <a href="/" class="brand-lockup" aria-label="ShopEase Home">
        <span class="brand-logo" aria-hidden="true">S</span>
        <span class="brand-text">
          <strong>ShopEase</strong>
          <small>Smart Online Store</small>
        </span>
      </a>

      <form class="header-search" action="/products" method="get" role="search">
        <label for="global-search" class="sr-only">Search products</label>
        <input
          id="global-search"
          type="search"
          name="q"
          value="{escape(search_query)}"
          placeholder="Search laptops, headphones, fashion, books..."
        />
        <button type="submit" class="btn btn-primary search-btn">Search</button>
      </form>

      <nav class="header-actions" aria-label="Primary actions">
        <div class="cat-dropdown">
          <a href="/products" class="nav-action {"active" if active_nav == "products" else ""}">
            <span>Shop All</span>
          </a>
          <div class="cat-dropdown-menu" aria-label="Quick categories">
            <a href="/products"><strong>All Categories</strong></a>
            {dropdown_categories}
          </div>
        </div>
        <a href="/offers" class="nav-action {"active" if active_nav == "offers" else ""}">
          <span>Offers</span>
        </a>
        <a href="/orders" class="nav-action {"active" if active_nav == "orders" else ""}">
          <span>My Orders</span>
        </a>
        {account_html}
        <a href="/wishlist" class="nav-action {"active" if active_nav == "wishlist" else ""}" aria-label="Wishlist">
          <span class="action-icon" aria-hidden="true">&#9825;</span>
          <span class="hide-sm">Wishlist</span>
          <span id="nav-wishlist-count" class="count-pill">{int(wishlist_count)}</span>
        </a>
        <a href="/cart" class="nav-action nav-cart {"active" if active_nav == "cart" else ""}" aria-label="Shopping Cart">
          <span class="action-icon" aria-hidden="true">&#128722;</span>
          <span class="hide-sm">Cart</span>
          <span id="nav-cart-count" class="count-pill count-pill-primary">{int(cart_count)}</span>
        </a>
        <button id="mobile-menu-btn" type="button" class="btn btn-ghost mobile-menu-toggle" aria-expanded="false" aria-controls="category-ribbon">
          Categories
        </button>
      </nav>
    </div>

    <div id="category-ribbon" class="category-ribbon">
      <div class="container ribbon-inner">
        <a href="/products" class="cat-link {"active" if active_nav == "products" and not active_category else ""}">All Products</a>
        {category_links}
      </div>
    </div>
  </header>

  <div id="toast-container" class="toast-container" aria-live="polite"></div>

  <main class="page-main">
    {content_html}
  </main>

  <footer class="site-footer">
    <div class="container footer-grid">
      <div class="footer-brand">
        <a href="/" class="brand-lockup">
          <span class="brand-logo" aria-hidden="true">S</span>
          <span class="brand-text">
            <strong>ShopEase</strong>
            <small>Curated Commerce + SENTINEL Target</small>
          </span>
        </a>
        <p class="footer-desc">
          Modern full-stack demonstration e-commerce platform built with Python, FastAPI, SQLite, HTML, CSS, and Vanilla JS.
          Monitored autonomously by SENTINEL AIOps.
        </p>
        <div class="footer-badges">
          <span class="trust-chip">Demo Storefront</span>
          <span class="trust-chip">Free Shipping $50+</span>
          <span class="trust-chip">30-Day Demo Returns</span>
        </div>
      </div>

      <div>
        <h4>Top Categories</h4>
        <ul class="footer-list">{cat_footer_a}</ul>
      </div>

      <div>
        <h4>More Departments</h4>
        <ul class="footer-list">{cat_footer_b}</ul>
      </div>

      <div>
        <h4>Customer Care</h4>
        <ul class="footer-list">{help_footer}</ul>
      </div>

      <div>
        <h4>Account &amp; Ops</h4>
        <ul class="footer-list">
          <li><a href="/cart">Shopping Cart</a></li>
          <li><a href="/wishlist">Saved Wishlist</a></li>
          <li><a href="/checkout">Demo Checkout</a></li>
          <li><a href="/orders">My Orders</a></li>
          <li><a href="/offers">Offers &amp; Coupons</a></li>
          <li><a href="/login">Sign In / Register</a></li>
          <li><a href="/simulator">Failure Simulator (Read-Only)</a></li>
        </ul>
      </div>
    </div>
    <div class="footer-bottom">
      <div class="container footer-bottom-inner">
        <span>ShopEase Demo E-Commerce Platform — No real transactions or payments are processed.</span>
        <span>SENTINEL Endpoints: <code>/health</code> • <code>/metrics</code> • <code>/logs</code> • <code>/api/failures</code></span>
      </div>
    </div>
  </footer>

  <script src="/static/store.js?v=20261206"></script>
  {extra_scripts}
</body>
</html>"""
