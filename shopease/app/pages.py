"""Simple HTML page builders for ShopEase."""

from html import escape

from app.failures import FAILURE_DEFINITIONS


def render_layout(title: str, content_html: str, active_nav: str = "") -> str:
    """Wrap page content in a shared navigation bar and layout."""
    nav_items = [
        ("home", "/", "Home"),
        ("products", "/products", "Products"),
        ("login", "/login", "Login"),
        ("simulator", "/simulator", "Failure Simulator"),
    ]
    links_html = "".join(
        f'<a href="{href}" class="{"active" if key == active_nav else ""}">{label}</a>'
        for key, href, label in nav_items
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{escape(title)} — ShopEase</title>
  <link rel="stylesheet" href="/static/styles.css" />
</head>
<body>
  <header class="navbar">
    <div class="nav-inner">
      <a href="/" class="brand">ShopEase</a>
      <nav class="nav-links">{links_html}</nav>
    </div>
  </header>
  <main class="container">
    {content_html}
  </main>
</body>
</html>"""


def render_home_page() -> str:
    """Render the ShopEase home page."""
    content = """
    <section class="hero">
      <h1>Welcome to ShopEase</h1>
      <p>
        A lightweight demo e-commerce store built with Python and FastAPI.
        ShopEase acts as the monitored application for <strong>SENTINEL</strong>.
      </p>
      <div class="actions">
        <a href="/products" class="btn btn-primary">Browse Products</a>
        <a href="/login" class="btn">Simulated Login</a>
        <a href="/simulator" class="btn">Open Failure Simulator</a>
      </div>
    </section>

    <section class="panel">
      <h2>Endpoints Exposed to SENTINEL</h2>
      <p>SENTINEL can poll these endpoints to monitor ShopEase health, metrics, and error logs:</p>
      <ul class="endpoint-list">
        <li><a href="/health">/health</a> — <code>GET</code> Health status of ShopEase and its SQLite database</li>
        <li><a href="/metrics">/metrics</a> — <code>GET</code> Request count, error rate, uptime, and latency</li>
        <li><a href="/logs">/logs</a> — <code>GET</code> Recent application logs and errors</li>
        <li><a href="/api/failures">/api/failures</a> — <code>GET</code> Current failure simulation states</li>
      </ul>
    </section>
    """
    return render_layout("Home", content, active_nav="home")


def render_products_page(products: list[dict]) -> str:
    """Render the product catalog grid."""
    cards = []
    for product in products:
        cards.append(
            f"""
            <article class="card">
              <span class="category">{escape(str(product["category"]))}</span>
              <h2>{escape(str(product["name"]))}</h2>
              <p>{escape(str(product["description"]))}</p>
              <div class="price">${product["price"]:.2f}</div>
              <div class="stock">In stock: {int(product["stock"])}</div>
            </article>
            """
        )

    content = f"""
    <section class="panel">
      <h1>Product Catalog</h1>
      <p>Loaded live from ShopEase's SQLite database.</p>
    </section>
    <section class="grid">
      {"".join(cards)}
    </section>
    """
    return render_layout("Products", content, active_nav="products")


def render_login_page(
    message: str | None = None,
    is_error: bool = False,
    user: dict | None = None,
) -> str:
    """Render the simulated login form and status message."""
    alert_html = ""
    if message:
        alert_class = "alert-error" if is_error else "alert-success"
        alert_html = f'<div class="alert {alert_class}">{escape(message)}</div>'

    user_panel = ""
    if user:
        user_panel = f"""
        <div class="alert alert-info">
          Signed in as <strong>{escape(user["name"])}</strong> ({escape(user["email"])}).
        </div>
        """

    content = f"""
    <section class="panel form-box">
      <h1>Simulated Login</h1>
      <p>Demo account: <code>demo@shopease.com</code> / <code>demo123</code></p>
      {alert_html}
      {user_panel}
      <form method="post" action="/login">
        <div class="form-group">
          <label for="email">Email</label>
          <input id="email" name="email" type="email" value="demo@shopease.com" required />
        </div>
        <div class="form-group">
          <label for="password">Password</label>
          <input id="password" name="password" type="password" value="demo123" required />
        </div>
        <button type="submit" class="btn btn-primary">Sign In</button>
      </form>
    </section>
    """
    return render_layout("Login", content, active_nav="login")



def render_simulator_page(failure_states: dict[str, bool]) -> str:
    """Render a read-only view of the current failure states."""
    cards = []

    for key, info in FAILURE_DEFINITIONS.items():
        active = failure_states.get(key, False)
        badge_class = "badge-active" if active else "badge-inactive"
        badge_text = "ACTIVE" if active else "INACTIVE"

        cards.append(
            f"""
            <article class="card">
              <span class="badge {badge_class}">{badge_text}</span>
              <h2>{escape(info["label"])}</h2>
              <p>{escape(info["description"])}</p>
              <p class="sim-status">
                {"This failure is currently active." if active else "This failure is currently inactive."}
              </p>
            </article>
            """
        )

    content = f"""
    <section class="panel">
      <h1>Failure Simulator</h1>
      <p>
        This page displays the current status of simulated failures.
        Failure controls are available only through the authenticated
        SENTINEL dashboard.
      </p>
      <p>
        Visit <a href="/products">Products</a>,
        <a href="/login">Login</a>,
        <a href="/health">/health</a>, or
        <a href="/metrics">/metrics</a> to observe application behaviour.
      </p>
    </section>
    <section class="grid">
      {"".join(cards)}
    </section>
    """

    return render_layout("Failure Simulator", content, active_nav="simulator")

def render_error_page(status_code: int, title: str, message: str) -> str:
    """Render a clean HTML error page with a quick link back to controls."""
    content = f"""
    <section class="panel">
      <div class="alert alert-error">
        <strong>HTTP {status_code} — {escape(title)}</strong><br />
        {escape(message)}
      </div>
      <div class="actions">
        <a href="/simulator" class="btn btn-primary">Go to Failure Simulator</a>
        <a href="/" class="btn">Back to Home</a>
      </div>
    </section>
    """
    return render_layout(f"Error {status_code}", content)
