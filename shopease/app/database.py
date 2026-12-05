"""SQLite database helpers for ShopEase e-commerce platform and SENTINEL checks.

Preserves simulated 'db_failure' behavior on get_connection() so SENTINEL
can monitor and recover SQLite unavailability cleanly.
"""

from contextlib import closing
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import secrets
import sqlite3

from app.auth import hash_password, verify_password
from app.catalog_data import CATALOG_PRODUCTS, CATEGORIES, CATEGORY_BY_SLUG, COUPON_RULES
from app.failures import is_active
from app.product_art import ensure_product_images, get_product_image_urls

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = Path(os.getenv("SHOPEASE_DB_PATH", str(BASE_DIR / "shopease.db")))

ALLOWED_PAYMENT_METHODS = {"cod", "upi", "card"}
CANCELLABLE_STATUSES = {"Placed", "Confirmed", "Processing"}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_connection() -> sqlite3.Connection:
    """Return a SQLite connection unless database failure simulation is active."""
    if is_active("db_failure"):
        raise ConnectionError("Simulated database connection failure")

    conn = sqlite3.connect(DB_PATH, timeout=10.0)
    conn.row_factory = sqlite3.Row
    return conn


def _table_columns(conn: sqlite3.Connection, table_name: str) -> set[str]:
    rows = conn.execute(f"PRAGMA table_info({table_name})").fetchall()
    return {row[1] for row in rows}


def _ensure_columns(
    conn: sqlite3.Connection, table_name: str, columns_sql: dict[str, str]
) -> None:
    existing = _table_columns(conn, table_name)
    for col, col_def in columns_sql.items():
        if col not in existing:
            conn.execute(f"ALTER TABLE {table_name} ADD COLUMN {col} {col_def}")


def _calc_discount_percent(price: float, original_price: float) -> int:
    if original_price <= price or original_price <= 0:
        return 0
    return int(round(((original_price - price) / original_price) * 100))


def _hydrate_product(row: sqlite3.Row | dict) -> dict:
    item = dict(row)
    orig = float(item.get("original_price") or item["price"])
    if orig < float(item["price"]):
        orig = float(item["price"])
    discount_pct = int(
        item.get("discount_percent")
        if item.get("discount_percent") is not None
        else _calc_discount_percent(float(item["price"]), orig)
    )
    slug = str(item.get("slug") or f"product-{item['id']}")
    fallback_imgs = get_product_image_urls(slug)
    try:
        images = json.loads(item.get("images_json") or "[]")
    except ValueError:
        images = []
    if not images:
        images = fallback_imgs

    try:
        specs = json.loads(item.get("specs_json") or "{}")
    except ValueError:
        specs = {}

    stock = int(item.get("stock", 0))
    return {
        "id": int(item["id"]),
        "slug": slug,
        "name": str(item["name"]),
        "brand": str(item.get("brand") or "ShopEase"),
        "category": str(item["category"]),
        "category_slug": str(item.get("category_slug") or "electronics"),
        "price": round(float(item["price"]), 2),
        "original_price": round(orig, 2),
        "discount_percent": discount_pct,
        "stock": stock,
        "availability": (
            "Out of Stock" if stock <= 0 else "Low Stock" if stock <= 8 else "In Stock"
        ),
        "rating": round(float(item.get("rating") or 4.6), 1),
        "review_count": int(item.get("review_count") or 45),
        "popularity_score": int(item.get("popularity_score") or 75),
        "is_featured": bool(item.get("is_featured")),
        "is_bestseller": bool(item.get("is_bestseller")),
        "is_new_arrival": bool(item.get("is_new_arrival")),
        "short_description": str(item.get("short_description") or item["description"]),
        "description": str(item["description"]),
        "specs": specs,
        "image_url": str(item.get("image_url") or images[0]),
        "images": images,
        "created_at": str(item.get("created_at") or _now_iso()),
    }


def _seed_catalog(conn: sqlite3.Connection) -> None:
    """Seed or upgrade all 30 catalog products cleanly without losing IDs."""
    existing_by_name = {
        row[1]: int(row[0])
        for row in conn.execute("SELECT id, name FROM products").fetchall()
    }
    legacy_name_map = {
        "Wireless Headphones": "Wireless Headphones Pro ANC",
        "Mechanical Keyboard": "Mechanical Keyboard RGB Compact",
        "USB-C Multiport Hub": "USB-C 8-in-1 Multiport Hub",
        "Ergonomic Laptop Stand": "Ergonomic Aluminum Laptop Stand",
        "Smart Fitness Watch": "Smart Fitness Watch AMOLED",
        "LED Desk Lamp": "LED Architect Desk Lamp",
    }

    now = datetime.now(timezone.utc)
    for idx, prod in enumerate(CATALOG_PRODUCTS):
        slug = str(prod["slug"])
        images = get_product_image_urls(slug)
        discount_pct = _calc_discount_percent(
            float(prod["price"]), float(prod["original_price"])
        )
        specs_json = json.dumps(prod["specs"])
        images_json = json.dumps(images)
        created_at = (now - timedelta(days=max(0, 35 - idx))).isoformat()

        # Check if either current name or original 6-item legacy name exists
        matched_id = existing_by_name.get(str(prod["name"]))
        if matched_id is None:
            for old_name, new_name in legacy_name_map.items():
                if new_name == prod["name"] and old_name in existing_by_name:
                    matched_id = existing_by_name[old_name]
                    break

        if matched_id is not None:
            conn.execute(
                """
                UPDATE products
                SET name = ?, slug = ?, brand = ?, category = ?, category_slug = ?,
                    price = ?, original_price = ?, discount_percent = ?,
                    rating = ?, review_count = ?, popularity_score = ?,
                    is_featured = ?, is_bestseller = ?, is_new_arrival = ?,
                    short_description = ?, description = ?, specs_json = ?,
                    image_url = ?, images_json = ?,
                    created_at = COALESCE(created_at, ?)
                WHERE id = ?
                """,
                (
                    prod["name"],
                    slug,
                    prod["brand"],
                    prod["category"],
                    prod["category_slug"],
                    prod["price"],
                    prod["original_price"],
                    discount_pct,
                    prod["rating"],
                    prod["review_count"],
                    prod["popularity_score"],
                    1 if prod["is_featured"] else 0,
                    1 if prod["is_bestseller"] else 0,
                    1 if prod["is_new_arrival"] else 0,
                    prod["short_description"],
                    prod["description"],
                    specs_json,
                    images[0],
                    images_json,
                    created_at,
                    matched_id,
                ),
            )
        else:
            conn.execute(
                """
                INSERT INTO products (
                    name, slug, brand, category, category_slug,
                    price, original_price, discount_percent, stock,
                    rating, review_count, popularity_score,
                    is_featured, is_bestseller, is_new_arrival,
                    short_description, description, specs_json,
                    image_url, images_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    prod["name"],
                    slug,
                    prod["brand"],
                    prod["category"],
                    prod["category_slug"],
                    prod["price"],
                    prod["original_price"],
                    discount_pct,
                    prod["stock"],
                    prod["rating"],
                    prod["review_count"],
                    prod["popularity_score"],
                    1 if prod["is_featured"] else 0,
                    1 if prod["is_bestseller"] else 0,
                    1 if prod["is_new_arrival"] else 0,
                    prod["short_description"],
                    prod["description"],
                    specs_json,
                    images[0],
                    images_json,
                    created_at,
                ),
            )


def _seed_sample_orders(conn: sqlite3.Connection, demo_user_id: int) -> None:
    """Seed two clearly labeled sample orders for demo@shopease.com on first run."""
    count = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
    if count > 0:
        return

    now = datetime.now(timezone.utc)
    products = {
        row[1]: dict(zip(["id", "name", "category", "price", "original_price", "image_url"], row))
        for row in conn.execute(
            "SELECT id, name, category, price, original_price, image_url FROM products"
        ).fetchall()
    }
    p1 = products.get("Wireless Headphones Pro ANC")
    p2 = products.get("USB-C 8-in-1 Multiport Hub")
    p3 = products.get("Designing Resilient Cloud Systems (Hardcover)")
    if not (p1 and p2 and p3):
        return

    owner_key = f"user:{demo_user_id}"
    addr1 = json.dumps(
        {
            "full_name": "Alex Demo",
            "email": "demo@shopease.com",
            "phone": "+1 555-0194",
            "address": "742 Evergreen Cloud Way, Suite 4B",
            "city": "Austin",
            "state": "TX",
            "postal_code": "78701",
        }
    )

    samples = [
        {
            "order_number": "ORD-SAMPLE-1001",
            "days_ago": 9,
            "status": "Delivered",
            "payment_method": "card",
            "payment_summary": "Demo Card (Sample Visa **** 4242)",
            "coupon_code": "SHOPEASE10",
            "coupon_discount": 11.90,
            "items": [(p1, 1), (p2, 1)],
        },
        {
            "order_number": "ORD-SAMPLE-1002",
            "days_ago": 2,
            "status": "Confirmed",
            "payment_method": "upi",
            "payment_summary": "Demo UPI (sample@upi)",
            "coupon_code": "",
            "coupon_discount": 0.0,
            "items": [(p3, 1)],
        },
    ]

    for sample in samples:
        created = (now - timedelta(days=sample["days_ago"])).isoformat()
        sub = round(sum(float(p["price"]) * qty for p, qty in sample["items"]), 2)
        mrp = round(sum(float(p["original_price"]) * qty for p, qty in sample["items"]), 2)
        prod_disc = round(max(0.0, mrp - sub), 2)
        ship = 0.0 if sub >= 50.0 else 4.99
        total = round(max(0.0, sub - sample["coupon_discount"]) + ship, 2)

        cur = conn.execute(
            """
            INSERT INTO orders (
                order_number, owner_key, user_id, customer_name, customer_email,
                shipping_address_json, subtotal, product_discount, coupon_code,
                coupon_discount, shipping_fee, total_amount, payment_method,
                payment_summary, status, is_sample, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
            """,
            (
                sample["order_number"],
                owner_key,
                demo_user_id,
                "Alex Demo",
                "demo@shopease.com",
                addr1,
                sub,
                prod_disc,
                sample["coupon_code"],
                sample["coupon_discount"],
                ship,
                total,
                sample["payment_method"],
                sample["payment_summary"],
                sample["status"],
                created,
                created,
            ),
        )
        oid = int(cur.lastrowid)
        for p, qty in sample["items"]:
            conn.execute(
                """
                INSERT INTO order_items (
                    order_id, product_id, product_name, category,
                    unit_price, original_price, quantity, line_total, image_url
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    oid,
                    p["id"],
                    p["name"],
                    p["category"],
                    p["price"],
                    p["original_price"],
                    qty,
                    round(float(p["price"]) * qty, 2),
                    p["image_url"],
                ),
            )


def init_db() -> None:
    """Create/migrate SQLite tables, seed catalog, demo user, and sample orders."""
    ensure_product_images()
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(DB_PATH, timeout=10.0)) as conn:
        conn.execute("PRAGMA journal_mode=WAL;")
        cursor = conn.cursor()

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                category TEXT NOT NULL,
                price REAL NOT NULL,
                stock INTEGER NOT NULL,
                description TEXT NOT NULL
            )
            """
        )
        _ensure_columns(
            conn,
            "products",
            {
                "slug": "TEXT",
                "brand": "TEXT DEFAULT 'ShopEase'",
                "category_slug": "TEXT DEFAULT 'electronics'",
                "original_price": "REAL DEFAULT 0",
                "discount_percent": "INTEGER DEFAULT 0",
                "rating": "REAL DEFAULT 4.6",
                "review_count": "INTEGER DEFAULT 50",
                "popularity_score": "INTEGER DEFAULT 80",
                "is_featured": "INTEGER DEFAULT 0",
                "is_bestseller": "INTEGER DEFAULT 0",
                "is_new_arrival": "INTEGER DEFAULT 0",
                "short_description": "TEXT",
                "specs_json": "TEXT DEFAULT '{}'",
                "image_url": "TEXT",
                "images_json": "TEXT DEFAULT '[]'",
                "created_at": "TEXT",
            },
        )

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL
            )
            """
        )
        _ensure_columns(
            conn,
            "users",
            {
                "phone": "TEXT DEFAULT ''",
                "default_address": "TEXT DEFAULT ''",
                "city": "TEXT DEFAULT ''",
                "state": "TEXT DEFAULT ''",
                "postal_code": "TEXT DEFAULT ''",
                "created_at": "TEXT",
            },
        )

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS cart_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                owner_key TEXT NOT NULL,
                product_id INTEGER NOT NULL,
                quantity INTEGER NOT NULL CHECK(quantity > 0),
                updated_at TEXT NOT NULL,
                UNIQUE(owner_key, product_id)
            )
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS wishlist_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                owner_key TEXT NOT NULL,
                product_id INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                UNIQUE(owner_key, product_id)
            )
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_number TEXT UNIQUE NOT NULL,
                owner_key TEXT NOT NULL,
                user_id INTEGER,
                customer_name TEXT NOT NULL,
                customer_email TEXT NOT NULL,
                shipping_address_json TEXT NOT NULL,
                subtotal REAL NOT NULL,
                product_discount REAL NOT NULL,
                coupon_code TEXT NOT NULL DEFAULT '',
                coupon_discount REAL NOT NULL DEFAULT 0,
                shipping_fee REAL NOT NULL DEFAULT 0,
                total_amount REAL NOT NULL,
                payment_method TEXT NOT NULL,
                payment_summary TEXT NOT NULL,
                status TEXT NOT NULL,
                is_sample INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS order_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL,
                product_id INTEGER NOT NULL,
                product_name TEXT NOT NULL,
                category TEXT NOT NULL,
                unit_price REAL NOT NULL,
                original_price REAL NOT NULL,
                quantity INTEGER NOT NULL,
                line_total REAL NOT NULL,
                image_url TEXT NOT NULL
            )
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS newsletter_subscribers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT UNIQUE NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )

        _seed_catalog(conn)

        demo_row = cursor.execute(
            "SELECT id, password FROM users WHERE email = ?",
            ("demo@shopease.com",),
        ).fetchone()
        if not demo_row:
            cursor.execute(
                """
                INSERT INTO users (name, email, password, phone, default_address, city, state, postal_code, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    "Alex Demo",
                    "demo@shopease.com",
                    hash_password("demo123"),
                    "+1 555-0194",
                    "742 Evergreen Cloud Way, Suite 4B",
                    "Austin",
                    "TX",
                    "78701",
                    _now_iso(),
                ),
            )
            demo_user_id = int(cursor.lastrowid)
        else:
            demo_user_id = int(demo_row[0])
            if not str(demo_row[1]).startswith("pbkdf2_sha256$"):
                cursor.execute(
                    "UPDATE users SET password = ? WHERE id = ?",
                    (hash_password(str(demo_row[1])), demo_user_id),
                )

        _seed_sample_orders(conn, demo_user_id)
        conn.commit()


def check_connection() -> bool:
    """Run a lightweight query to verify the database is reachable."""
    with closing(get_connection()) as conn:
        conn.execute("SELECT 1").fetchone()
    return True


def list_products() -> list[dict]:
    """Fetch all products from SQLite (compatible with existing callers)."""
    with closing(get_connection()) as conn:
        rows = conn.execute("SELECT * FROM products ORDER BY id").fetchall()
    return [_hydrate_product(row) for row in rows]


def query_products(
    *,
    category_slug: str | None = None,
    q: str | None = None,
    min_price: float | None = None,
    max_price: float | None = None,
    min_rating: float | None = None,
    in_stock_only: bool = False,
    discounted_only: bool = False,
    featured_only: bool = False,
    bestseller_only: bool = False,
    new_arrival_only: bool = False,
    sort_by: str = "popularity",
) -> list[dict]:
    """Filter and sort products cleanly using parameterized SQLite queries."""
    clauses: list[str] = []
    params: list[object] = []

    if category_slug and category_slug in CATEGORY_BY_SLUG:
        clauses.append("category_slug = ?")
        params.append(category_slug)

    if q and q.strip():
        needle = f"%{q.strip().lower()}%"
        clauses.append(
            "(LOWER(name) LIKE ? OR LOWER(brand) LIKE ? OR LOWER(category) LIKE ? OR LOWER(description) LIKE ?)"
        )
        params.extend([needle, needle, needle, needle])

    if min_price is not None and min_price >= 0:
        clauses.append("price >= ?")
        params.append(float(min_price))

    if max_price is not None and max_price >= 0:
        clauses.append("price <= ?")
        params.append(float(max_price))

    if min_rating is not None and min_rating > 0:
        clauses.append("rating >= ?")
        params.append(float(min_rating))

    if in_stock_only:
        clauses.append("stock > 0")

    if discounted_only:
        clauses.append("discount_percent > 0")

    if featured_only:
        clauses.append("is_featured = 1")

    if bestseller_only:
        clauses.append("is_bestseller = 1")

    if new_arrival_only:
        clauses.append("is_new_arrival = 1")

    order_map = {
        "price_asc": "price ASC, id ASC",
        "price_desc": "price DESC, id ASC",
        "popularity": "popularity_score DESC, rating DESC, id ASC",
        "newest": "is_new_arrival DESC, created_at DESC, id DESC",
        "discount": "discount_percent DESC, popularity_score DESC",
        "rating": "rating DESC, review_count DESC",
    }
    order_sql = order_map.get(sort_by, order_map["popularity"])
    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""

    with closing(get_connection()) as conn:
        rows = conn.execute(
            f"SELECT * FROM products {where_sql} ORDER BY {order_sql}",
            tuple(params),
        ).fetchall()
    return [_hydrate_product(row) for row in rows]


def get_product(product_id: int) -> dict | None:
    """Fetch a single product by ID."""
    with closing(get_connection()) as conn:
        row = conn.execute("SELECT * FROM products WHERE id = ?", (int(product_id),)).fetchone()
    return _hydrate_product(row) if row else None


def get_related_products(
    product_id: int, category_slug: str, limit: int = 4
) -> list[dict]:
    """Return related products in the same or popular categories."""
    with closing(get_connection()) as conn:
        rows = conn.execute(
            """
            SELECT * FROM products
            WHERE id != ?
            ORDER BY CASE WHEN category_slug = ? THEN 0 ELSE 1 END,
                     popularity_score DESC, id ASC
            LIMIT ?
            """,
            (int(product_id), category_slug, int(limit)),
        ).fetchall()
    return [_hydrate_product(row) for row in rows]


def get_category_summaries() -> list[dict]:
    """Return all 10 shopping categories enriched with product counts & min prices."""
    with closing(get_connection()) as conn:
        rows = conn.execute(
            """
            SELECT category_slug, COUNT(*) AS cnt, MIN(price) AS min_price, MAX(discount_percent) AS max_disc
            FROM products
            GROUP BY category_slug
            """
        ).fetchall()
    stats = {r["category_slug"]: dict(r) for r in rows}
    results = []
    for cat in CATEGORIES:
        st = stats.get(cat["slug"], {})
        results.append(
            {
                **cat,
                "product_count": int(st.get("cnt", 0)),
                "starting_price": round(float(st.get("min_price") or 0), 2),
                "max_discount": int(st.get("max_disc") or 0),
            }
        )
    return results


def verify_user(email: str, password: str) -> dict | None:
    """Validate user credentials against SQLite without returning password hashes."""
    normalized_email = email.strip().lower()
    with closing(get_connection()) as conn:
        row = conn.execute(
            """
            SELECT id, name, email, password, phone, default_address, city, state, postal_code
            FROM users WHERE email = ?
            """,
            (normalized_email,),
        ).fetchone()
    if not row:
        return None
    if not verify_password(password, str(row["password"])):
        return None
    item = dict(row)
    item.pop("password", None)
    return item


def get_user_by_id(user_id: int) -> dict | None:
    """Fetch public profile fields for a logged-in user."""
    with closing(get_connection()) as conn:
        row = conn.execute(
            """
            SELECT id, name, email, phone, default_address, city, state, postal_code, created_at
            FROM users WHERE id = ?
            """,
            (int(user_id),),
        ).fetchone()
    return dict(row) if row else None


def register_user(
    name: str, email: str, password: str, phone: str = ""
) -> tuple[bool, str, dict | None]:
    """Create a new ShopEase user account with PBKDF2 password hashing."""
    clean_name = name.strip()
    clean_email = email.strip().lower()
    if len(clean_name) < 2:
        return False, "Full name must be at least 2 characters.", None
    if "@" not in clean_email or "." not in clean_email.split("@")[-1]:
        return False, "Please enter a valid email address.", None
    if len(password) < 6:
        return False, "Password must be at least 6 characters.", None

    with closing(get_connection()) as conn:
        existing = conn.execute(
            "SELECT id FROM users WHERE email = ?", (clean_email,)
        ).fetchone()
        if existing:
            return False, "An account with this email already exists.", None

        cursor = conn.execute(
            """
            INSERT INTO users (name, email, password, phone, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (clean_name, clean_email, hash_password(password), phone.strip(), _now_iso()),
        )
        conn.commit()
        user_id = int(cursor.lastrowid)

    return True, "Account created successfully!", get_user_by_id(user_id)


def update_user_profile(
    user_id: int,
    *,
    name: str,
    phone: str,
    default_address: str,
    city: str,
    state: str,
    postal_code: str,
) -> dict | None:
    """Update user profile and default delivery address."""
    with closing(get_connection()) as conn:
        conn.execute(
            """
            UPDATE users
            SET name = ?, phone = ?, default_address = ?, city = ?, state = ?, postal_code = ?
            WHERE id = ?
            """,
            (
                name.strip(),
                phone.strip(),
                default_address.strip(),
                city.strip(),
                state.strip(),
                postal_code.strip(),
                int(user_id),
            ),
        )
        conn.commit()
    return get_user_by_id(user_id)


def merge_guest_data(guest_owner: str, user_owner: str) -> None:
    """Merge guest cart & wishlist items into signed-in user's account."""
    if not guest_owner.startswith("guest:") or guest_owner == user_owner:
        return
    now = _now_iso()
    with closing(get_connection()) as conn:
        guest_cart = conn.execute(
            "SELECT product_id, quantity FROM cart_items WHERE owner_key = ?",
            (guest_owner,),
        ).fetchall()
        for row in guest_cart:
            pid, qty = int(row["product_id"]), int(row["quantity"])
            existing = conn.execute(
                "SELECT quantity FROM cart_items WHERE owner_key = ? AND product_id = ?",
                (user_owner, pid),
            ).fetchone()
            if existing:
                conn.execute(
                    "UPDATE cart_items SET quantity = MIN(quantity + ?, 20), updated_at = ? WHERE owner_key = ? AND product_id = ?",
                    (qty, now, user_owner, pid),
                )
            else:
                conn.execute(
                    "INSERT INTO cart_items (owner_key, product_id, quantity, updated_at) VALUES (?, ?, ?, ?)",
                    (user_owner, pid, qty, now),
                )
        conn.execute("DELETE FROM cart_items WHERE owner_key = ?", (guest_owner,))

        guest_wish = conn.execute(
            "SELECT product_id FROM wishlist_items WHERE owner_key = ?",
            (guest_owner,),
        ).fetchall()
        for row in guest_wish:
            conn.execute(
                "INSERT OR IGNORE INTO wishlist_items (owner_key, product_id, created_at) VALUES (?, ?, ?)",
                (user_owner, int(row["product_id"]), now),
            )
        conn.execute("DELETE FROM wishlist_items WHERE owner_key = ?", (guest_owner,))

        # Re-assign any guest-placed orders on login so history remains visible
        uid = int(user_owner.split(":", 1)[1]) if user_owner.startswith("user:") else None
        conn.execute(
            "UPDATE orders SET owner_key = ?, user_id = COALESCE(user_id, ?) WHERE owner_key = ?",
            (user_owner, uid, guest_owner),
        )
        conn.commit()


def validate_coupon(
    coupon_code: str | None, items: list[dict], subtotal: float
) -> dict:
    """Validate coupon code against rules and return computed discount details."""
    clean = (coupon_code or "").strip().upper()
    if not clean:
        return {"valid": False, "code": "", "discount": 0.0, "message": "", "rule": None}

    rule = COUPON_RULES.get(clean)
    if not rule:
        return {
            "valid": False,
            "code": clean,
            "discount": 0.0,
            "message": f"Coupon '{clean}' is not recognized. Visit Offers & Deals to view active codes.",
            "rule": None,
        }

    cats = list(rule["categories"])
    eligible_subtotal = (
        round(sum(it["line_total"] for it in items if it["category_slug"] in cats), 2)
        if cats
        else subtotal
    )
    if cats and eligible_subtotal <= 0:
        return {
            "valid": False,
            "code": clean,
            "discount": 0.0,
            "message": f"{clean} applies only to selected categories.",
            "rule": rule,
        }

    min_sub = float(rule["min_subtotal"])
    if eligible_subtotal < min_sub:
        need = round(min_sub - eligible_subtotal, 2)
        return {
            "valid": False,
            "code": clean,
            "discount": 0.0,
            "message": f"Add ${need:.2f} more in eligible items to unlock {clean} (min ${min_sub:.2f}).",
            "rule": rule,
        }

    if rule["type"] == "percent":
        raw_disc = eligible_subtotal * (float(rule["value"]) / 100.0)
        disc = min(raw_disc, float(rule["max_discount"]))
    else:
        disc = min(float(rule["value"]), eligible_subtotal)

    disc = round(min(disc, subtotal), 2)
    return {
        "valid": True,
        "code": clean,
        "discount": disc,
        "message": f"Coupon {clean} applied! You saved ${disc:.2f}.",
        "rule": rule,
    }


def get_cart(owner_key: str, coupon_code: str | None = None) -> dict:
    """Return full cart line items, totals, discounts, shipping, and coupon result."""
    with closing(get_connection()) as conn:
        rows = conn.execute(
            """
            SELECT c.quantity, p.*
            FROM cart_items c
            JOIN products p ON p.id = c.product_id
            WHERE c.owner_key = ?
            ORDER BY c.id DESC
            """,
            (owner_key,),
        ).fetchall()

    items: list[dict] = []
    mrp_subtotal = 0.0
    subtotal = 0.0
    total_qty = 0

    for row in rows:
        prod = _hydrate_product(row)
        qty = max(1, int(row["quantity"]))
        line_mrp = round(prod["original_price"] * qty, 2)
        line_total = round(prod["price"] * qty, 2)
        mrp_subtotal += line_mrp
        subtotal += line_total
        total_qty += qty
        items.append(
            {
                **prod,
                "quantity": qty,
                "line_mrp": line_mrp,
                "line_total": line_total,
            }
        )

    mrp_subtotal = round(mrp_subtotal, 2)
    subtotal = round(subtotal, 2)
    product_discount = round(max(0.0, mrp_subtotal - subtotal), 2)
    coupon_info = validate_coupon(coupon_code, items, subtotal) if items else {
        "valid": False,
        "code": (coupon_code or "").strip().upper(),
        "discount": 0.0,
        "message": "",
        "rule": None,
    }
    coupon_discount = float(coupon_info["discount"]) if coupon_info["valid"] else 0.0
    shipping_fee = 0.0 if (subtotal == 0.0 or subtotal >= 50.0) else 4.99
    final_total = round(max(0.0, subtotal - coupon_discount) + shipping_fee, 2)
    free_shipping_remaining = round(max(0.0, 50.0 - subtotal), 2) if subtotal > 0 else 50.0

    return {
        "items": items,
        "item_count": total_qty,
        "distinct_count": len(items),
        "mrp_subtotal": mrp_subtotal,
        "subtotal": subtotal,
        "product_discount": product_discount,
        "coupon": coupon_info,
        "coupon_discount": coupon_discount,
        "shipping_fee": shipping_fee,
        "free_shipping_threshold": 50.0,
        "free_shipping_remaining": free_shipping_remaining,
        "final_total": final_total,
        "total_savings": round(product_discount + coupon_discount, 2),
    }


def add_to_cart(
    owner_key: str, product_id: int, quantity: int = 1
) -> tuple[bool, str, dict | None]:
    """Add quantity of product to cart, enforcing stock limits."""
    qty_req = max(1, min(int(quantity), 20))
    now = _now_iso()
    with closing(get_connection()) as conn:
        prod = conn.execute(
            "SELECT id, name, stock FROM products WHERE id = ?", (int(product_id),)
        ).fetchone()
        if not prod:
            return False, "Product not found.", None
        stock = int(prod["stock"])
        if stock <= 0:
            return False, f"{prod['name']} is currently out of stock.", None

        existing = conn.execute(
            "SELECT quantity FROM cart_items WHERE owner_key = ? AND product_id = ?",
            (owner_key, int(product_id)),
        ).fetchone()
        new_qty = qty_req + (int(existing["quantity"]) if existing else 0)
        if new_qty > stock:
            new_qty = stock

        if existing:
            conn.execute(
                "UPDATE cart_items SET quantity = ?, updated_at = ? WHERE owner_key = ? AND product_id = ?",
                (new_qty, now, owner_key, int(product_id)),
            )
        else:
            conn.execute(
                "INSERT INTO cart_items (owner_key, product_id, quantity, updated_at) VALUES (?, ?, ?, ?)",
                (owner_key, int(product_id), new_qty, now),
            )
        conn.commit()
    return True, f"Added {prod['name']} to your cart.", get_cart(owner_key)


def update_cart_quantity(
    owner_key: str, product_id: int, quantity: int
) -> tuple[bool, str, dict]:
    """Update item quantity or remove item when quantity <= 0."""
    qty = int(quantity)
    with closing(get_connection()) as conn:
        if qty <= 0:
            conn.execute(
                "DELETE FROM cart_items WHERE owner_key = ? AND product_id = ?",
                (owner_key, int(product_id)),
            )
            conn.commit()
            return True, "Item removed from cart.", get_cart(owner_key)

        prod = conn.execute(
            "SELECT name, stock FROM products WHERE id = ?", (int(product_id),)
        ).fetchone()
        if not prod:
            return False, "Product not found.", get_cart(owner_key)
        stock = int(prod["stock"])
        if stock <= 0:
            return False, f"{prod['name']} is out of stock.", get_cart(owner_key)

        capped = min(qty, stock, 20)
        conn.execute(
            "UPDATE cart_items SET quantity = ?, updated_at = ? WHERE owner_key = ? AND product_id = ?",
            (capped, _now_iso(), owner_key, int(product_id)),
        )
        conn.commit()
    return True, "Cart updated.", get_cart(owner_key)


def remove_from_cart(owner_key: str, product_id: int) -> dict:
    """Remove a product from the cart."""
    with closing(get_connection()) as conn:
        conn.execute(
            "DELETE FROM cart_items WHERE owner_key = ? AND product_id = ?",
            (owner_key, int(product_id)),
        )
        conn.commit()
    return get_cart(owner_key)


def get_wishlist(owner_key: str) -> dict:
    """Return all saved wishlist products for the owner."""
    with closing(get_connection()) as conn:
        rows = conn.execute(
            """
            SELECT p.*
            FROM wishlist_items w
            JOIN products p ON p.id = w.product_id
            WHERE w.owner_key = ?
            ORDER BY w.id DESC
            """,
            (owner_key,),
        ).fetchall()
    items = [_hydrate_product(row) for row in rows]
    return {"items": items, "count": len(items), "product_ids": [i["id"] for i in items]}


def add_to_wishlist(owner_key: str, product_id: int) -> tuple[bool, str, dict]:
    """Save a product to the wishlist."""
    with closing(get_connection()) as conn:
        prod = conn.execute(
            "SELECT id, name FROM products WHERE id = ?", (int(product_id),)
        ).fetchone()
        if not prod:
            return False, "Product not found.", get_wishlist(owner_key)
        conn.execute(
            "INSERT OR IGNORE INTO wishlist_items (owner_key, product_id, created_at) VALUES (?, ?, ?)",
            (owner_key, int(product_id), _now_iso()),
        )
        conn.commit()
    return True, f"Saved {prod['name']} to your wishlist.", get_wishlist(owner_key)


def remove_from_wishlist(owner_key: str, product_id: int) -> dict:
    """Remove a product from the wishlist."""
    with closing(get_connection()) as conn:
        conn.execute(
            "DELETE FROM wishlist_items WHERE owner_key = ? AND product_id = ?",
            (owner_key, int(product_id)),
        )
        conn.commit()
    return get_wishlist(owner_key)


def move_wishlist_to_cart(owner_key: str, product_id: int) -> tuple[bool, str, dict, dict]:
    """Move a saved product from wishlist to cart."""
    ok, msg, cart = add_to_cart(owner_key, product_id, quantity=1)
    if ok:
        remove_from_wishlist(owner_key, product_id)
        return True, f"Moved item to cart.", cart or get_cart(owner_key), get_wishlist(owner_key)
    return False, msg, cart or get_cart(owner_key), get_wishlist(owner_key)


def get_nav_counts(owner_key: str) -> tuple[int, int]:
    """Return lightweight (cart_item_count, wishlist_count) for navigation badges."""
    with closing(get_connection()) as conn:
        c_row = conn.execute(
            "SELECT COALESCE(SUM(quantity), 0) FROM cart_items WHERE owner_key = ?",
            (owner_key,),
        ).fetchone()
        w_row = conn.execute(
            "SELECT COUNT(*) FROM wishlist_items WHERE owner_key = ?",
            (owner_key,),
        ).fetchone()
    return int(c_row[0] or 0), int(w_row[0] or 0)


def create_order(
    *,
    owner_key: str,
    user_id: int | None,
    shipping_address: dict[str, str],
    payment_method: str,
    payment_note: str = "",
    coupon_code: str = "",
) -> tuple[bool, str, dict | None]:
    """Validate cart & stock, place a demo order in SQLite, and clear cart."""
    method = payment_method.strip().lower()
    if method not in ALLOWED_PAYMENT_METHODS:
        return False, "Please choose Cash on Delivery, Demo UPI, or Demo Card.", None

    required_fields = ("full_name", "email", "phone", "address", "city", "state", "postal_code")
    for field in required_fields:
        if not str(shipping_address.get(field, "")).strip():
            return False, f"Missing required delivery field: {field.replace('_', ' ')}.", None

    cart = get_cart(owner_key, coupon_code=coupon_code)
    if not cart["items"]:
        return False, "Your shopping cart is empty.", None

    if method == "cod":
        payment_summary = "Cash on Delivery (Demo)"
    elif method == "upi":
        clean_upi = (payment_note or "demo@upi").strip()[:48]
        payment_summary = f"Demo UPI ({clean_upi})"
    else:
        payment_summary = "Demo Card (Virtual **** 4242 — No real charge)"

    now = _now_iso()
    order_number = f"ORD-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{secrets.token_hex(2).upper()}"
    applied_coupon = cart["coupon"]["code"] if cart["coupon"]["valid"] else ""

    with closing(get_connection()) as conn:
        for item in cart["items"]:
            row = conn.execute(
                "SELECT stock, name FROM products WHERE id = ?", (item["id"],)
            ).fetchone()
            if not row or int(row["stock"]) < item["quantity"]:
                avail = int(row["stock"]) if row else 0
                return (
                    False,
                    f"Insufficient stock for {item['name']} (only {avail} available).",
                    None,
                )

        for item in cart["items"]:
            conn.execute(
                "UPDATE products SET stock = stock - ? WHERE id = ? AND stock >= ?",
                (item["quantity"], item["id"], item["quantity"]),
            )

        cur = conn.execute(
            """
            INSERT INTO orders (
                order_number, owner_key, user_id, customer_name, customer_email,
                shipping_address_json, subtotal, product_discount, coupon_code,
                coupon_discount, shipping_fee, total_amount, payment_method,
                payment_summary, status, is_sample, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Confirmed', 0, ?, ?)
            """,
            (
                order_number,
                owner_key,
                user_id,
                shipping_address["full_name"].strip(),
                shipping_address["email"].strip().lower(),
                json.dumps(shipping_address),
                cart["subtotal"],
                cart["product_discount"],
                applied_coupon,
                cart["coupon_discount"],
                cart["shipping_fee"],
                cart["final_total"],
                method,
                payment_summary,
                now,
                now,
            ),
        )
        order_id = int(cur.lastrowid)

        for item in cart["items"]:
            conn.execute(
                """
                INSERT INTO order_items (
                    order_id, product_id, product_name, category,
                    unit_price, original_price, quantity, line_total, image_url
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    order_id,
                    item["id"],
                    item["name"],
                    item["category"],
                    item["price"],
                    item["original_price"],
                    item["quantity"],
                    item["line_total"],
                    item["image_url"],
                ),
            )

        conn.execute("DELETE FROM cart_items WHERE owner_key = ?", (owner_key,))
        conn.commit()

    return True, f"Order {order_number} placed successfully!", get_order(owner_key, order_number)


def _hydrate_order(conn: sqlite3.Connection, row: sqlite3.Row) -> dict:
    order = dict(row)
    order["is_sample"] = bool(order["is_sample"])
    try:
        order["shipping_address"] = json.loads(order.pop("shipping_address_json") or "{}")
    except ValueError:
        order["shipping_address"] = {}

    items = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM order_items WHERE order_id = ? ORDER BY id",
            (order["id"],),
        ).fetchall()
    ]
    order["items"] = items
    order["can_cancel"] = order["status"] in CANCELLABLE_STATUSES
    return order


def list_orders(owner_key: str) -> list[dict]:
    """List orders for the current owner (including sample demo orders if demo user)."""
    with closing(get_connection()) as conn:
        rows = conn.execute(
            "SELECT * FROM orders WHERE owner_key = ? ORDER BY is_sample ASC, id DESC",
            (owner_key,),
        ).fetchall()
        return [_hydrate_order(conn, row) for row in rows]


def get_order(owner_key: str, order_ref: str) -> dict | None:
    """Fetch one order by order_number or numeric ID scoped cleanly to owner_key."""
    ref = str(order_ref).strip()
    with closing(get_connection()) as conn:
        if ref.isdigit():
            row = conn.execute(
                "SELECT * FROM orders WHERE owner_key = ? AND (id = ? OR order_number = ?)",
                (owner_key, int(ref), ref),
            ).fetchone()
        else:
            row = conn.execute(
                "SELECT * FROM orders WHERE owner_key = ? AND order_number = ?",
                (owner_key, ref),
            ).fetchone()
        return _hydrate_order(conn, row) if row else None


def cancel_order(owner_key: str, order_ref: str) -> tuple[bool, str, dict | None]:
    """Cancel an order if eligible and restore product stock."""
    order = get_order(owner_key, order_ref)
    if not order:
        return False, "Order not found.", None
    if order["status"] not in CANCELLABLE_STATUSES:
        return False, f"Order cannot be cancelled while status is '{order['status']}'.", order

    with closing(get_connection()) as conn:
        conn.execute(
            "UPDATE orders SET status = 'Cancelled', updated_at = ? WHERE id = ?",
            (_now_iso(), order["id"]),
        )
        for item in order["items"]:
            conn.execute(
                "UPDATE products SET stock = stock + ? WHERE id = ?",
                (int(item["quantity"]), int(item["product_id"])),
            )
        conn.commit()
    return True, f"Order {order['order_number']} has been cancelled.", get_order(owner_key, str(order["id"]))


def subscribe_newsletter(email: str) -> tuple[bool, str]:
    """Record a newsletter subscription in SQLite."""
    clean = email.strip().lower()
    if "@" not in clean or "." not in clean.split("@")[-1]:
        return False, "Please enter a valid email address."
    with closing(get_connection()) as conn:
        existing = conn.execute(
            "SELECT id FROM newsletter_subscribers WHERE email = ?", (clean,)
        ).fetchone()
        if existing:
            return True, "You are already subscribed to ShopEase deals and updates!"
        conn.execute(
            "INSERT INTO newsletter_subscribers (email, created_at) VALUES (?, ?)",
            (clean, _now_iso()),
        )
        conn.commit()
    return True, "Subscribed! Watch for weekly ShopEase deals and coupons."
