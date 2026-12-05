"""HTML page builders and read-only Failure Simulator / error views for ShopEase."""

from html import escape

from app.failures import FAILURE_DEFINITIONS
from app.pages_account import (
    render_cart_page,
    render_checkout_page,
    render_login_page,
    render_order_detail_page,
    render_orders_page,
    render_profile_page,
    render_register_page,
    render_wishlist_page,
)
from app.pages_store import (
    render_catalog_page,
    render_home_page,
    render_info_page,
    render_offers_page,
    render_product_detail_page,
)
from app.ui_components import render_layout, render_product_card


def render_products_page(
    products: list[dict],
    *,
    user: dict | None = None,
    cart_count: int = 0,
    wishlist_count: int = 0,
    wishlist_ids: set[int] | None = None,
) -> str:
    """Compatibility helper rendering the catalog view."""
    return render_catalog_page(
        products,
        user=user,
        cart_count=cart_count,
        wishlist_count=wishlist_count,
        wishlist_ids=wishlist_ids,
    )


def render_simulator_page(
    failure_states: dict[str, bool],
    *,
    user: dict | None = None,
    cart_count: int = 0,
    wishlist_count: int = 0,
) -> str:
    """Render a strictly read-only view of current failure simulation states."""
    cards = []
    for key, info in FAILURE_DEFINITIONS.items():
        active = bool(failure_states.get(key, False))
        badge_class = "badge-active" if active else "badge-inactive"
        badge_text = "ACTIVE" if active else "INACTIVE"
        cards.append(
            f"""
            <article class="sim-card">
              <span class="sim-badge {badge_class}">{badge_text}</span>
              <h2>{escape(info["label"])}</h2>
              <p>{escape(info["description"])}</p>
              <p class="sim-status">
                {"This failure is currently active." if active else "This failure is currently inactive."}
              </p>
            </article>
            """
        )

    content = f"""
    <section class="page-banner">
      <div class="container">
        <div class="breadcrumb"><a href="/">Home</a> &rsaquo; <span>System Status / Failure Simulator</span></div>
        <h1>Failure Simulator Status</h1>
        <p>
          This page displays the current status of simulated failures.
          Failure controls are available only through the authenticated SENTINEL dashboard.
        </p>
      </div>
    </section>

    <section class="section-block">
      <div class="container">
        <div class="panel-card mb-lg">
          <p class="mb-sm">
            Explore <a href="/products">Products</a>, <a href="/login">Login</a>,
            <code>/health</code>, or <code>/metrics</code> to inspect application behavior.
          </p>
          <p class="muted-meta">
            SENTINEL endpoints: <code>GET /health</code> • <code>GET /metrics</code> • <code>GET /logs</code> • <code>GET /api/failures</code>
          </p>
        </div>
        <div class="sim-grid">{"".join(cards)}</div>
      </div>
    </section>
    """
    return render_layout(
        "Failure Simulator",
        content,
        active_nav="simulator",
        user=user,
        cart_count=cart_count,
        wishlist_count=wishlist_count,
    )


def render_error_page(
    status_code: int,
    title: str,
    message: str,
    *,
    user: dict | None = None,
    cart_count: int = 0,
    wishlist_count: int = 0,
) -> str:
    """Render a clean HTML error page without exposing internal secrets."""
    content = f"""
    <section class="section-block">
      <div class="container">
        <div class="panel-card">
          <div class="alert alert-error">
            <strong>HTTP {int(status_code)} &mdash; {escape(title)}</strong><br />
            {escape(message)}
          </div>
          <div class="cta-inline mt-md">
            <a href="/" class="btn btn-primary">Back to Home</a>
            <a href="/products" class="btn btn-outline">Browse Products</a>
            <a href="/simulator" class="btn btn-ghost">System Status</a>
          </div>
        </div>
      </div>
    </section>
    """
    return render_layout(
        f"Error {int(status_code)}",
        content,
        user=user,
        cart_count=cart_count,
        wishlist_count=wishlist_count,
    )


__all__ = [
    "render_cart_page",
    "render_catalog_page",
    "render_checkout_page",
    "render_error_page",
    "render_home_page",
    "render_info_page",
    "render_login_page",
    "render_offers_page",
    "render_order_detail_page",
    "render_orders_page",
    "render_product_card",
    "render_product_detail_page",
    "render_products_page",
    "render_profile_page",
    "render_register_page",
    "render_simulator_page",
    "render_wishlist_page",
]
