"""Storefront discovery pages for ShopEase: Home, Catalog, Product Details, Offers, and Help."""

from html import escape

from app.catalog_data import CATEGORIES, CATEGORY_BY_SLUG, COUPON_RULES
from app.ui_components import (
    HELP_LINKS,
    format_price,
    render_layout,
    render_product_card,
    render_stars,
)


def render_home_page(
    *,
    categories: list[dict],
    featured: list[dict],
    bestsellers: list[dict],
    new_arrivals: list[dict],
    deals: list[dict],
    recommended: list[dict],
    user: dict | None = None,
    cart_count: int = 0,
    wishlist_count: int = 0,
    wishlist_ids: set[int] | None = None,
) -> str:
    """Render the complete ShopEase e-commerce homepage."""
    cat_cards = "".join(
        f"""
        <a href="/category/{escape(c["slug"])}" class="category-tile">
          <div class="cat-dot" style="background:{escape(c["accent"])}"></div>
          <div class="cat-tile-body">
            <h3>{escape(c["name"])}</h3>
            <p>{escape(c["tagline"])}</p>
            <div class="cat-tile-meta">
              <span>{int(c["product_count"])} items</span>
              <span>From {format_price(c["starting_price"])}</span>
            </div>
          </div>
        </a>
        """
        for c in categories
    )

    hero_spotlights = "".join(
        f"""
        <a href="/product/{int(p["id"])}" class="hero-mini-card">
          <img src="{escape(str(p["image_url"]))}" alt="{escape(str(p["name"]))}" />
          <div>
            <span class="hero-mini-badge">-{int(p["discount_percent"])}%</span>
            <strong>{escape(str(p["name"]))}</strong>
            <span>{format_price(p["price"])}</span>
          </div>
        </a>
        """
        for p in featured[:3]
    )

    coupon_strip = "".join(
        f"""
        <div class="offer-chip">
          <div>
            <strong>{escape(str(rule["code"]))}</strong>
            <span>{escape(str(rule["title"]))}</span>
          </div>
          <button type="button" class="btn btn-sm btn-light" data-copy-coupon="{escape(str(rule["code"]))}">
            Copy Code
          </button>
        </div>
        """
        for rule in list(COUPON_RULES.values())[:3]
    )

    content = f"""
    <section class="hero-section">
      <div class="container hero-grid">
        <div class="hero-copy">
          <span class="eyebrow">SEASONAL TECH &amp; LIFESTYLE EVENT</span>
          <h1>Everything You Need, Delivered Smartly.</h1>
          <p>
            Discover curated electronics, smartphones, laptops, wardrobe essentials, home appliances, books,
            and fitness gear at everyday savings. Free shipping on orders over $50.
          </p>
          <div class="hero-ctas">
            <a href="/products" class="btn btn-primary btn-lg">Shop All Products</a>
            <a href="/offers" class="btn btn-outline btn-lg">Explore Today's Deals</a>
          </div>
          <div class="hero-stats">
            <div><strong>30+</strong><span>Curated Products</span></div>
            <div><strong>10</strong><span>Shopping Categories</span></div>
            <div><strong>Up to 33%</strong><span>Daily Markdowns</span></div>
          </div>
        </div>
        <div class="hero-showcase">
          <div class="hero-showcase-head">
            <span>Trending Now</span>
            <a href="/products?sort=popularity">View all &rarr;</a>
          </div>
          <div class="hero-mini-stack">
            {hero_spotlights}
          </div>
        </div>
      </div>
    </section>

    <section class="section-block">
      <div class="container">
        <div class="section-head">
          <div>
            <h2>Popular Shopping Categories</h2>
            <p class="section-sub">Explore 10 dedicated departments tailored for tech, style, home, and fitness.</p>
          </div>
          <a href="/products" class="link-arrow">Browse full catalog &rarr;</a>
        </div>
        <div class="category-grid">{cat_cards}</div>
      </div>
    </section>

    <section class="section-block section-tinted">
      <div class="container">
        <div class="section-head">
          <div>
            <h2>Featured Products</h2>
            <p class="section-sub">Hand-picked top performers loved for quality and reliability.</p>
          </div>
          <a href="/products?sort=popularity" class="link-arrow">See all featured &rarr;</a>
        </div>
        <div class="product-grid">
          {"".join(render_product_card(p, wishlist_ids) for p in featured[:4])}
        </div>
      </div>
    </section>

    <section class="section-block">
      <div class="container">
        <div class="deals-banner">
          <div class="deals-banner-copy">
            <span class="eyebrow">LIMITED TIME OFFERS</span>
            <h2>Special Offers &amp; Stackable Coupon Codes</h2>
            <p>Apply an active promo code right inside your cart to unlock extra savings at checkout.</p>
            <a href="/offers" class="btn btn-primary">View All Offers &amp; Coupons</a>
          </div>
          <div class="coupon-chip-col">
            {coupon_strip}
          </div>
        </div>

        <div class="section-head mt-lg">
          <div>
            <h2>Top Discounted Deals</h2>
            <p class="section-sub">Biggest price drops across laptops, fashion, home brewers, and gear.</p>
          </div>
          <a href="/offers" class="link-arrow">All discounted items &rarr;</a>
        </div>
        <div class="product-grid">
          {"".join(render_product_card(p, wishlist_ids) for p in deals[:4])}
        </div>
      </div>
    </section>

    <section class="section-block section-tinted">
      <div class="container">
        <div class="section-head">
          <div>
            <h2>Best-Selling Products</h2>
            <p class="section-sub">Customer favorites with verified high ratings and fast dispatch.</p>
          </div>
          <a href="/products?sort=popularity" class="link-arrow">Shop bestsellers &rarr;</a>
        </div>
        <div class="product-grid">
          {"".join(render_product_card(p, wishlist_ids) for p in bestsellers[:4])}
        </div>
      </div>
    </section>

    <section class="section-block">
      <div class="container">
        <div class="section-head">
          <div>
            <h2>New Arrivals</h2>
            <p class="section-sub">Freshly stocked releases across mobiles, apparel, and home lifestyle.</p>
          </div>
          <a href="/products?sort=newest" class="link-arrow">Explore newest &rarr;</a>
        </div>
        <div class="product-grid">
          {"".join(render_product_card(p, wishlist_ids) for p in new_arrivals[:4])}
        </div>
      </div>
    </section>

    <section class="section-block section-tinted">
      <div class="container">
        <div class="section-head">
          <div>
            <h2>Recommended For You</h2>
            <p class="section-sub">Smart everyday upgrades to round out your setup.</p>
          </div>
          <a href="/products?sort=rating" class="link-arrow">Top rated picks &rarr;</a>
        </div>
        <div class="product-grid">
          {"".join(render_product_card(p, wishlist_ids) for p in recommended[:4])}
        </div>
      </div>
    </section>

    <section class="section-block">
      <div class="container">
        <div class="newsletter-card">
          <div>
            <h2>Join the ShopEase Insider List</h2>
            <p>Get early access to seasonal sales, restock alerts, and subscriber-only coupon codes.</p>
          </div>
          <form id="newsletter-form" class="newsletter-form">
            <label for="newsletter-email" class="sr-only">Email address</label>
            <input id="newsletter-email" name="email" type="email" placeholder="you@example.com" required />
            <button type="submit" class="btn btn-primary">Subscribe</button>
          </form>
        </div>
      </div>
    </section>
    """
    return render_layout(
        "Home",
        content,
        active_nav="home",
        user=user,
        cart_count=cart_count,
        wishlist_count=wishlist_count,
    )


def render_catalog_page(
    products: list[dict],
    *,
    category_slug: str = "",
    q: str = "",
    min_price: str = "",
    max_price: str = "",
    min_rating: str = "",
    in_stock_only: bool = False,
    discounted_only: bool = False,
    sort_by: str = "popularity",
    user: dict | None = None,
    cart_count: int = 0,
    wishlist_count: int = 0,
    wishlist_ids: set[int] | None = None,
) -> str:
    """Render searchable, filterable, sortable product catalog and category pages."""
    cat_info = CATEGORY_BY_SLUG.get(category_slug)
    page_title = cat_info["name"] if cat_info else "All Products"
    subtitle = (
        cat_info["tagline"]
        if cat_info
        else "Browse our complete collection across all 10 shopping categories."
    )

    cat_options = ['<option value="">All Categories</option>']
    for c in CATEGORIES:
        sel = "selected" if c["slug"] == category_slug else ""
        cat_options.append(
            f'<option value="{escape(c["slug"])}" {sel}>{escape(c["name"])}</option>'
        )

    rating_options = "".join(
        f'<option value="{val}" {"selected" if min_rating == val else ""}>{label}</option>'
        for val, label in [
            ("", "Any Rating"),
            ("4.0", "4.0 Stars & Up"),
            ("4.5", "4.5 Stars & Up"),
            ("4.8", "4.8 Stars & Up"),
        ]
    )

    sort_options = "".join(
        f'<option value="{val}" {"selected" if sort_by == val else ""}>{label}</option>'
        for val, label in [
            ("popularity", "Sort: Popularity"),
            ("newest", "Sort: Newest Arrivals"),
            ("price_asc", "Sort: Price (Low to High)"),
            ("price_desc", "Sort: Price (High to Low)"),
            ("discount", "Sort: Biggest Discount"),
        ]
    )

    if products:
        cards_html = f'<div class="product-grid">{"".join(render_product_card(p, wishlist_ids) for p in products)}</div>'
    else:
        cards_html = """
        <div class="empty-panel">
          <h3>No matching products found</h3>
          <p>Try widening your price range, clearing search keywords, or browsing all categories.</p>
          <a href="/products" class="btn btn-primary">Reset All Filters</a>
        </div>
        """

    form_action = f"/category/{escape(category_slug)}" if category_slug else "/products"
    reset_url = form_action

    content = f"""
    <section class="page-banner">
      <div class="container">
        <div class="breadcrumb">
          <a href="/">Home</a> &rsaquo;
          <a href="/products">Products</a>
          {f' &rsaquo; <span>{escape(page_title)}</span>' if cat_info else ''}
        </div>
        <h1>{escape(page_title)}</h1>
        <p>{escape(subtitle)}</p>
      </div>
    </section>

    <section class="section-block">
      <div class="container catalog-layout">
        <aside class="filter-sidebar">
          <form method="get" action="{form_action}" class="filter-form">
            <div class="filter-head">
              <h3>Filters</h3>
              <a href="{reset_url}" class="reset-link">Clear</a>
            </div>

            <div class="form-group">
              <label for="filter-q">Keyword Search</label>
              <input id="filter-q" type="text" name="q" value="{escape(q)}" placeholder="Name, brand, spec..." />
            </div>

            {"" if category_slug else f'''
            <div class="form-group">
              <label for="filter-cat">Category</label>
              <select id="filter-cat" name="category">{"".join(cat_options)}</select>
            </div>
            '''}

            <div class="form-row-2">
              <div class="form-group">
                <label for="filter-min-price">Min Price ($)</label>
                <input id="filter-min-price" type="number" step="1" min="0" name="min_price" value="{escape(min_price)}" placeholder="0" />
              </div>
              <div class="form-group">
                <label for="filter-max-price">Max Price ($)</label>
                <input id="filter-max-price" type="number" step="1" min="0" name="max_price" value="{escape(max_price)}" placeholder="1200" />
              </div>
            </div>

            <div class="form-group">
              <label for="filter-rating">Customer Rating</label>
              <select id="filter-rating" name="min_rating">{rating_options}</select>
            </div>

            <div class="form-group checkbox-group">
              <label class="check-label">
                <input type="checkbox" name="in_stock" value="true" {"checked" if in_stock_only else ""} />
                <span>In Stock Only</span>
              </label>
              <label class="check-label">
                <input type="checkbox" name="discounted" value="true" {"checked" if discounted_only else ""} />
                <span>Special Discounts Only</span>
              </label>
            </div>

            <div class="form-group">
              <label for="filter-sort">Sort Order</label>
              <select id="filter-sort" name="sort">{sort_options}</select>
            </div>

            <button type="submit" class="btn btn-primary btn-block">Apply Filters</button>
          </form>
        </aside>

        <div class="catalog-results">
          <div class="results-toolbar">
            <span class="results-count">
              Showing <strong>{len(products)}</strong> product{"s" if len(products) != 1 else ""}
              {f'for "<strong>{escape(q)}</strong>"' if q else ''}
            </span>
            <div class="quick-sort-links">
              <span class="muted-meta">Quick sort:</span>
              <a href="{form_action}?sort=price_asc" class="sort-pill {"active" if sort_by == "price_asc" else ""}">Price Low-High</a>
              <a href="{form_action}?sort=price_desc" class="sort-pill {"active" if sort_by == "price_desc" else ""}">Price High-Low</a>
              <a href="{form_action}?sort=popularity" class="sort-pill {"active" if sort_by == "popularity" else ""}">Popular</a>
              <a href="{form_action}?sort=newest" class="sort-pill {"active" if sort_by == "newest" else ""}">Newest</a>
            </div>
          </div>
          {cards_html}
        </div>
      </div>
    </section>
    """
    return render_layout(
        page_title,
        content,
        active_nav="products",
        active_category=category_slug,
        search_query=q,
        user=user,
        cart_count=cart_count,
        wishlist_count=wishlist_count,
    )


def render_product_detail_page(
    product: dict,
    related: list[dict],
    *,
    user: dict | None = None,
    cart_count: int = 0,
    wishlist_count: int = 0,
    wishlist_ids: set[int] | None = None,
) -> str:
    """Render individual product detail page with gallery, specs, qty selector, Buy Now, and related items."""
    pid = int(product["id"])
    stock = int(product["stock"])
    out_of_stock = stock <= 0
    in_wishlist = bool(wishlist_ids and pid in wishlist_ids)
    images = list(product.get("images") or [product["image_url"]])
    savings = round(max(0.0, float(product["original_price"]) - float(product["price"])), 2)

    thumbs_html = "".join(
        f"""
        <button type="button" class="gallery-thumb {"active" if idx == 0 else ""}" data-gallery-src="{escape(img)}">
          <img src="{escape(img)}" alt="{escape(product["name"])} view {idx + 1}" />
        </button>
        """
        for idx, img in enumerate(images)
    )

    specs_rows = "".join(
        f"<tr><th>{escape(str(k))}</th><td>{escape(str(v))}</td></tr>"
        for k, v in (product.get("specs") or {}).items()
    )

    availability_badge = (
        '<span class="stock-tag stock-out">Out of Stock</span>'
        if out_of_stock
        else f'<span class="stock-tag stock-ok">In Stock ({stock} available)</span>'
        if stock > 8
        else f'<span class="stock-tag stock-low">Low Stock (Only {stock} left)</span>'
    )

    content = f"""
    <section class="section-block">
      <div class="container">
        <div class="breadcrumb mb-md">
          <a href="/">Home</a> &rsaquo;
          <a href="/category/{escape(product["category_slug"])}">{escape(product["category"])}</a> &rsaquo;
          <span>{escape(product["name"])}</span>
        </div>

        <div class="pdp-grid">
          <div class="pdp-gallery">
            <div class="pdp-main-frame">
              <img id="pdp-main-img" src="{escape(images[0])}" alt="{escape(product["name"])}" />
            </div>
            <div class="pdp-thumbs">{thumbs_html}</div>
          </div>

          <div class="pdp-info">
            <div class="pdp-brand-row">
              <span class="product-cat">{escape(product["brand"])}</span>
              {availability_badge}
            </div>
            <h1>{escape(product["name"])}</h1>

            <div class="rating-row">
              {render_stars(float(product["rating"]))}
              <strong>{float(product["rating"]):.1f}</strong>
              <span class="review-count">({int(product["review_count"])} customer reviews)</span>
            </div>

            <div class="pdp-pricing">
              <span class="pdp-price-now">{format_price(product["price"])}</span>
              {f'<span class="pdp-price-orig">{format_price(product["original_price"])}</span>' if savings > 0 else ''}
              {f'<span class="p-badge badge-sale">Save {format_price(savings)} ({int(product["discount_percent"])}% OFF)</span>' if savings > 0 else ''}
            </div>

            <p class="pdp-desc">{escape(product["description"])}</p>

            <div class="pdp-purchase-box">
              <div class="qty-control-group">
                <label for="pdp-qty">Quantity</label>
                <div class="qty-stepper">
                  <button type="button" id="pdp-qty-dec" {"disabled" if out_of_stock else ""} aria-label="Decrease quantity">&minus;</button>
                  <input id="pdp-qty" type="number" value="1" min="1" max="{max(1, min(stock, 20))}" {"disabled" if out_of_stock else ""} />
                  <button type="button" id="pdp-qty-inc" {"disabled" if out_of_stock else ""} aria-label="Increase quantity">+</button>
                </div>
              </div>

              <div class="pdp-cta-row">
                <button
                  type="button"
                  id="pdp-add-cart"
                  class="btn btn-primary btn-lg flex-1"
                  data-add-cart-pdp="{pid}"
                  {"disabled" if out_of_stock else ""}
                >
                  {"Out of Stock" if out_of_stock else "Add to Cart"}
                </button>
                <button
                  type="button"
                  id="pdp-buy-now"
                  class="btn btn-accent btn-lg flex-1"
                  data-buy-now="{pid}"
                  {"disabled" if out_of_stock else ""}
                >
                  Buy Now
                </button>
                <button
                  type="button"
                  class="btn btn-outline btn-lg"
                  data-wishlist-toggle="{pid}"
                  aria-pressed="{"true" if in_wishlist else "false"}"
                >
                  {"&#9829; Saved" if in_wishlist else "&#9825; Wishlist"}
                </button>
              </div>
            </div>

            <div class="pdp-perks">
              <div>&#128666; Free shipping on orders over $50</div>
              <div>&#128260; 30-day hassle-free demo returns</div>
              <div>&#127991; Use <strong>SHOPEASE10</strong> in Cart for 10% off</div>
            </div>

            <div class="specs-panel">
              <h3>Technical Specifications</h3>
              <table class="specs-table">
                <tbody>{specs_rows}</tbody>
              </table>
            </div>
          </div>
        </div>

        <div class="related-section mt-xl">
          <div class="section-head">
            <h2>Related Products</h2>
            <a href="/category/{escape(product["category_slug"])}" class="link-arrow">More in {escape(product["category"])} &rarr;</a>
          </div>
          <div class="product-grid">
            {"".join(render_product_card(r, wishlist_ids) for r in related)}
          </div>
        </div>
      </div>
    </section>
    """
    return render_layout(
        product["name"],
        content,
        active_nav="products",
        active_category=product["category_slug"],
        user=user,
        cart_count=cart_count,
        wishlist_count=wishlist_count,
    )


def render_offers_page(
    deals: list[dict],
    categories: list[dict],
    *,
    user: dict | None = None,
    cart_count: int = 0,
    wishlist_count: int = 0,
    wishlist_ids: set[int] | None = None,
) -> str:
    """Render Offers & Deals page with coupons, rules, featured collections, and discounted items."""
    coupon_cards = "".join(
        f"""
        <article class="coupon-card">
          <div class="coupon-top">
            <span class="coupon-badge">{escape(str(rule["badge"]))}</span>
            <code class="coupon-code">{escape(str(rule["code"]))}</code>
          </div>
          <h3>{escape(str(rule["title"]))}</h3>
          <p>{escape(str(rule["description"]))}</p>
          <div class="coupon-meta">
            <span>Min Spend: ${float(rule["min_subtotal"]):.0f}</span>
            <span>Max Discount: ${float(rule["max_discount"]):.0f}</span>
          </div>
          <div class="coupon-actions">
            <button type="button" class="btn btn-primary btn-sm" data-copy-coupon="{escape(str(rule["code"]))}">
              Copy Code
            </button>
            <a href="/cart?coupon={escape(str(rule["code"]))}" class="btn btn-outline btn-sm">Apply in Cart</a>
          </div>
        </article>
        """
        for rule in COUPON_RULES.values()
    )

    collections = [
        ("Remote Workspace Upgrades", "Ergonomic stands, monitors, keyboards & lamps.", "/products?category=laptops-computers&sort=rating"),
        ("Creator & Audio Studio", "Noise-cancelling headphones, 4K cameras & Bluetooth audio.", "/category/electronics"),
        ("Seasonal Wardrobe Refresh", "Organic hoodies, linen dresses, shirts & loafers.", "/category/fashion-clothing"),
        ("Daily Fitness Essentials", "Smartwatches, cork yoga mats & adjustable weights.", "/category/sports-fitness"),
    ]
    collection_cards = "".join(
        f"""
        <a href="{href}" class="collection-card">
          <h3>{escape(title)}</h3>
          <p>{escape(desc)}</p>
          <span class="link-arrow">Shop collection &rarr;</span>
        </a>
        """
        for title, desc, href in collections
    )

    content = f"""
    <section class="page-banner banner-accent">
      <div class="container">
        <span class="eyebrow">TODAY'S DEALS &amp; SAVINGS</span>
        <h1>Offers, Coupons &amp; Featured Collections</h1>
        <p>Every deal applies transparent pricing rules and calculates discounts automatically in your cart.</p>
      </div>
    </section>

    <section class="section-block">
      <div class="container">
        <div class="section-head">
          <div>
            <h2>Active Coupon Codes</h2>
            <p class="section-sub">Copy a coupon code or apply it directly to your shopping cart.</p>
          </div>
        </div>
        <div class="coupon-grid">{coupon_cards}</div>

        <div class="section-head mt-xl">
          <div>
            <h2>Featured Collections</h2>
            <p class="section-sub">Curated bundles for work, study, travel, and home living.</p>
          </div>
        </div>
        <div class="collection-grid">{collection_cards}</div>

        <div class="section-head mt-xl">
          <div>
            <h2>Today's Discounted Products</h2>
            <p class="section-sub">Sorted by steepest price reductions across the store.</p>
          </div>
          <a href="/products?discounted=true&sort=discount" class="link-arrow">View all markdowns &rarr;</a>
        </div>
        <div class="product-grid">
          {"".join(render_product_card(p, wishlist_ids) for p in deals)}
        </div>
      </div>
    </section>
    """
    return render_layout(
        "Offers & Deals",
        content,
        active_nav="offers",
        user=user,
        cart_count=cart_count,
        wishlist_count=wishlist_count,
    )


def render_info_page(
    topic: str,
    *,
    contact_message: str = "",
    user: dict | None = None,
    cart_count: int = 0,
    wishlist_count: int = 0,
) -> str:
    """Render Help & Information pages (About, Contact, FAQs, Shipping, Returns, Privacy, Terms)."""
    pages_content = {
        "about": (
            "About ShopEase",
            """
            <p class="lead">ShopEase is a modern full-stack e-commerce demonstration platform built with Python, FastAPI, SQLite, HTML, CSS, and Vanilla JavaScript.</p>
            <h3>Our Mission</h3>
            <p>We combine an intuitive online shopping experience—featuring 10 structured categories, smart product discovery, persistent cart &amp; wishlist state, multi-step demo checkout, and order tracking—with real-time observability for our paired <strong>SENTINEL AIOps</strong> monitoring &amp; recovery engine.</p>
            <h3>Built for Reliability &amp; Transparency</h3>
            <p>All product prices, stock counts, coupon discounts, user accounts, and order records live in SQLite with safe parameterized queries. No real payment processing or external tracking takes place on this demo site.</p>
            """,
        ),
        "contact": (
            "Contact Us",
            f"""
            <p class="lead">Need help with an order, coupon rule, or demo walkthrough? Reach out to the ShopEase Demo Support team.</p>
            <div class="info-cards-2">
              <div class="info-box"><strong>Customer Care Email</strong><p>support@shopease-demo.example</p></div>
              <div class="info-box"><strong>Demo Support Hours</strong><p>Monday &ndash; Saturday, 9:00 AM &ndash; 6:00 PM</p></div>
            </div>
            {f'<div class="alert alert-success">{escape(contact_message)}</div>' if contact_message else ''}
            <form method="post" action="/contact" class="card-form mt-md">
              <h3>Send a Demo Support Message</h3>
              <div class="form-group"><label for="c-name">Your Name</label><input id="c-name" name="name" type="text" required /></div>
              <div class="form-group"><label for="c-email">Email</label><input id="c-email" name="email" type="email" required /></div>
              <div class="form-group"><label for="c-msg">Message</label><textarea id="c-msg" name="message" rows="4" required></textarea></div>
              <button type="submit" class="btn btn-primary">Send Message</button>
            </form>
            """,
        ),
        "faq": (
            "Frequently Asked Questions",
            """
            <div class="faq-list">
              <details open class="faq-item"><summary>Is ShopEase a real store or a demonstration site?</summary><p>ShopEase is a complete demonstration e-commerce platform. Orders and checkout steps save in SQLite for testing, and no real money or payment cards are charged.</p></details>
              <details class="faq-item"><summary>How do coupon codes work?</summary><p>Enter a code such as <strong>SHOPEASE10</strong>, <strong>WELCOME15</strong>, <strong>TECH20</strong>, or <strong>STYLE20</strong> in your Cart or Checkout page. Rules such as minimum subtotal and category restrictions are verified automatically by the server.</p></details>
              <details class="faq-item"><summary>What demo credentials can I use to sign in?</summary><p>Use <code>demo@shopease.com</code> with password <code>demo123</code>, or register your own test account on the Registration page.</p></details>
              <details class="faq-item"><summary>Can I cancel an order after checkout?</summary><p>Yes. Any order with status <strong>Placed</strong>, <strong>Confirmed</strong>, or <strong>Processing</strong> can be cancelled cleanly from the <strong>My Orders</strong> page, which also restores item stock.</p></details>
              <details class="faq-item"><summary>How does ShopEase integrate with SENTINEL AIOps?</summary><p>ShopEase exposes <code>/health</code>, <code>/metrics</code>, <code>/logs</code>, and <code>/api/failures</code> to SENTINEL while protecting failure simulation controls behind authenticated <code>X-ShopEase-Key</code> headers.</p></details>
            </div>
            """,
        ),
        "shipping": (
            "Shipping Information",
            """
            <p class="lead">Simple, predictable shipping rules across all orders.</p>
            <ul class="bullet-list">
              <li><strong>Free Standard Shipping:</strong> Automatically unlocked when your cart subtotal reaches <strong>$50.00 or more</strong>.</li>
              <li><strong>Standard Flat Rate:</strong> Orders under $50.00 carry a flat <strong>$4.99</strong> shipping charge.</li>
              <li><strong>Estimated Demo Delivery Windows:</strong> Metro areas 2&ndash;4 business days; nationwide 3&ndash;6 business days.</li>
              <li><strong>Order Tracking:</strong> Every placed demo order receives a unique Order ID (<code>ORD-YYYYMMDD-XXXX</code>) viewable in <a href="/orders">My Orders</a>.</li>
            </ul>
            """,
        ),
        "returns": (
            "Return & Refund Policy",
            """
            <p class="lead">Transparent return and cancellation rules for demonstration peace of mind.</p>
            <ul class="bullet-list">
              <li><strong>Instant Order Cancellation:</strong> Orders in <em>Placed</em>, <em>Confirmed</em>, or <em>Processing</em> status can be cancelled immediately from My Orders.</li>
              <li><strong>30-Day Return Window (Demo Policy):</strong> Items unused and in original packaging are eligible within 30 days of delivery.</li>
              <li><strong>Refund Timeline:</strong> Demo refunds reflect immediately upon cancellation since no real card transaction occurs.</li>
            </ul>
            """,
        ),
        "privacy": (
            "Privacy Policy",
            """
            <p class="lead">Your privacy matters—especially in a demo environment.</p>
            <ul class="bullet-list">
              <li><strong>Local SQLite Storage:</strong> Account profiles, carts, wishlists, and demo orders stay inside the ShopEase SQLite database.</li>
              <li><strong>Password Hashing:</strong> Passwords are hashed using salted PBKDF2-HMAC-SHA256 and never rendered in HTML or client JavaScript.</li>
              <li><strong>Payment Safety:</strong> Checkout uses simulated demo payment selections only and never collects or transmits real payment card numbers or CVVs.</li>
            </ul>
            """,
        ),
        "terms": (
            "Terms & Conditions",
            """
            <p class="lead">By browsing ShopEase you agree to the following demonstration terms:</p>
            <ul class="bullet-list">
              <li><strong>Demo Purposes Only:</strong> Product listings, pricing, coupons, and checkout confirmations simulate an online storefront and create no commercial contract.</li>
              <li><strong>Responsible Testing:</strong> Do not submit real personal sensitive data or real financial credentials into demo forms.</li>
              <li><strong>System Monitoring:</strong> Controlled fault injection is restricted strictly to authorized SENTINEL administrators.</li>
            </ul>
            """,
        ),
    }

    heading, body_html = pages_content.get(topic, pages_content["about"])
    sidebar_links = "".join(
        f'<a href="{href}" class="help-nav-link {"active" if key == topic else ""}">{escape(label)}</a>'
        for key, href, label in HELP_LINKS
    )

    content = f"""
    <section class="page-banner">
      <div class="container">
        <div class="breadcrumb"><a href="/">Home</a> &rsaquo; <span>{escape(heading)}</span></div>
        <h1>{escape(heading)}</h1>
      </div>
    </section>

    <section class="section-block">
      <div class="container help-layout">
        <aside class="help-sidebar">
          <h3>Help &amp; Info</h3>
          <nav class="help-nav">{sidebar_links}</nav>
        </aside>
        <article class="panel-card help-content">
          {body_html}
        </article>
      </div>
    </section>
    """
    return render_layout(
        heading,
        content,
        user=user,
        cart_count=cart_count,
        wishlist_count=wishlist_count,
    )
