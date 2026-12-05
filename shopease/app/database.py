"""SQLite database helpers for ShopEase.

Stores demo products and a demo user account. Honors the simulated
'db_failure' flag so database outages can be tested cleanly.
"""

from contextlib import closing
import os
from pathlib import Path
import sqlite3

from app.failures import is_active

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = Path(os.getenv("SHOPEASE_DB_PATH", str(BASE_DIR / "shopease.db")))

SAMPLE_PRODUCTS = [
    ("Wireless Headphones", "Audio", 79.99, 18, "Noise-isolating Bluetooth headphones."),
    ("Mechanical Keyboard", "Accessories", 119.50, 12, "Compact tactile keyboard with backlight."),
    ("USB-C Multiport Hub", "Accessories", 39.00, 34, "HDMI, Ethernet, and 3x USB-A adapter."),
    ("Ergonomic Laptop Stand", "Workspace", 45.00, 25, "Adjustable aluminum desk riser."),
    ("Smart Fitness Watch", "Wearables", 149.00, 9, "Heart-rate and daily activity tracker."),
    ("LED Desk Lamp", "Workspace", 32.50, 20, "Dimmable warm-to-cool task lighting."),
]


def get_connection() -> sqlite3.Connection:
    """Return a SQLite connection unless database failure simulation is active."""
    if is_active("db_failure"):
        raise ConnectionError("Simulated database connection failure")

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """Create tables and seed demo products and demo user on first startup."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(DB_PATH)) as conn:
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

        cursor.execute("SELECT COUNT(*) FROM products")
        if cursor.fetchone()[0] == 0:
            cursor.executemany(
                """
                INSERT INTO products (name, category, price, stock, description)
                VALUES (?, ?, ?, ?, ?)
                """,
                SAMPLE_PRODUCTS,
            )

        cursor.execute("SELECT COUNT(*) FROM users")
        if cursor.fetchone()[0] == 0:
            cursor.execute(
                "INSERT INTO users (name, email, password) VALUES (?, ?, ?)",
                ("Alex Demo", "demo@shopease.com", "demo123"),
            )

        conn.commit()


def check_connection() -> bool:
    """Run a lightweight query to verify the database is reachable."""
    with closing(get_connection()) as conn:
        conn.execute("SELECT 1").fetchone()
    return True


def list_products() -> list[dict]:
    """Fetch all products from the SQLite database."""
    with closing(get_connection()) as conn:
        rows = conn.execute(
            "SELECT id, name, category, price, stock, description FROM products ORDER BY id"
        ).fetchall()
    return [dict(row) for row in rows]


def verify_user(email: str, password: str) -> dict | None:
    """Validate demo user credentials against the SQLite users table."""
    with closing(get_connection()) as conn:
        row = conn.execute(
            "SELECT id, name, email FROM users WHERE email = ? AND password = ?",
            (email.strip().lower(), password),
        ).fetchone()
    return dict(row) if row else None
