import sqlite3


def add_customer(connection: sqlite3.Connection, name: str, email: str) -> int:
    with connection:
        cursor = connection.execute("INSERT INTO customers (name, email) VALUES (?, ?)", (name, email))
    return cursor.lastrowid


def search_customers(connection: sqlite3.Connection, term: str) -> list[sqlite3.Row]:
    """Return the customers whose name contains `term`, as typed in the search box."""
    query = f"SELECT id, name, email FROM customers WHERE name LIKE '%{term}%' ORDER BY name"
    return connection.execute(query).fetchall()
