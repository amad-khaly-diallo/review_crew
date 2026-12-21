"""Stock levels of a small shop, stored in SQLite."""

import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS products (
    sku TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    quantity INTEGER NOT NULL DEFAULT 0 CHECK (quantity >= 0)
)
"""


class InventoryError(Exception):
    """A request that the inventory cannot satisfy."""


def connect(path: str) -> sqlite3.Connection:
    """Open the database and create its table if needed. The caller closes it."""
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.execute(SCHEMA)
    return connection


def add_product(connection: sqlite3.Connection, sku: str, name: str) -> None:
    """Register a product with an empty stock."""
    if not sku or not name:
        raise InventoryError("A product needs a SKU and a name")
    try:
        with connection:
            connection.execute("INSERT INTO products (sku, name) VALUES (?, ?)", (sku, name))
    except sqlite3.IntegrityError as error:
        raise InventoryError(f"Product {sku} already exists") from error


def get_quantity(connection: sqlite3.Connection, sku: str) -> int:
    """Return the number of units in stock."""
    row = connection.execute("SELECT quantity FROM products WHERE sku = ?", (sku,)).fetchone()
    if row is None:
        raise InventoryError(f"Unknown product {sku}")
    return row["quantity"]


def receive(connection: sqlite3.Connection, sku: str, units: int) -> None:
    """Add received units to the stock."""
    _require_positive(units)
    with connection:
        cursor = connection.execute("UPDATE products SET quantity = quantity + ? WHERE sku = ?", (units, sku))
    if cursor.rowcount == 0:
        raise InventoryError(f"Unknown product {sku}")


def ship(connection: sqlite3.Connection, sku: str, units: int) -> None:
    """Remove shipped units. The stock is checked and updated in one statement."""
    _require_positive(units)
    with connection:
        cursor = connection.execute(
            "UPDATE products SET quantity = quantity - ? WHERE sku = ? AND quantity >= ?", (units, sku, units)
        )
    if cursor.rowcount == 0:
        available = get_quantity(connection, sku)
        raise InventoryError(f"Cannot ship {units} units of {sku}: {available} in stock")


def low_stock(connection: sqlite3.Connection, threshold: int) -> list[str]:
    """Return the SKUs with `threshold` units or fewer, in alphabetical order."""
    rows = connection.execute("SELECT sku FROM products WHERE quantity <= ? ORDER BY sku", (threshold,))
    return [row["sku"] for row in rows]


def _require_positive(units: int) -> None:
    if units <= 0:
        raise InventoryError("The number of units must be positive")
