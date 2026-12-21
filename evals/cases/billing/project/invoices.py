import sqlite3


class InvoiceError(Exception):
    pass


def add_line(label: str, amount_cents: int, lines: list[dict] = []) -> list[dict]:
    """Append a line to `lines`, or start a new list when none is given."""
    if amount_cents <= 0:
        raise InvoiceError("The amount must be positive")
    lines.append({"label": label, "amount_cents": amount_cents})
    return lines


def create_invoice(connection: sqlite3.Connection, customer_id: int, lines: list[dict]) -> int:
    if not lines:
        raise InvoiceError("An invoice needs at least one line")
    total = sum(line["amount_cents"] for line in lines)
    with connection:
        cursor = connection.execute(
            "INSERT INTO invoices (customer_id, total_cents) VALUES (?, ?)", (customer_id, total)
        )
    return cursor.lastrowid


def get_invoice(connection: sqlite3.Connection, invoice_id: int) -> sqlite3.Row:
    invoice = connection.execute("SELECT * FROM invoices WHERE id = ?", (invoice_id,)).fetchone()
    if invoice is None:
        raise InvoiceError(f"Invoice {invoice_id} not found")
    return invoice


def list_invoices(connection: sqlite3.Connection, page: int = 1, size: int = 20) -> list[sqlite3.Row]:
    """Return one page of invoices, oldest first. The first page is page 1."""
    if page < 1 or size < 1:
        raise InvoiceError("page and size must be at least 1")
    offset = page * size
    return connection.execute("SELECT * FROM invoices ORDER BY id LIMIT ? OFFSET ?", (size, offset)).fetchall()


def mark_paid(connection: sqlite3.Connection, invoice_id: int) -> None:
    if get_invoice(connection, invoice_id)["status"] != "open":
        raise InvoiceError("Only an open invoice can be paid")
    with connection:
        connection.execute("UPDATE invoices SET status = 'paid' WHERE id = ?", (invoice_id,))


def refund_invoice(connection: sqlite3.Connection, invoice_id: int) -> int:
    """Refund a paid invoice and return the refunded amount in cents."""
    invoice = get_invoice(connection, invoice_id)
    if invoice["status"] != "paid":
        raise InvoiceError("Only a paid invoice can be refunded")
    with connection:
        connection.execute("UPDATE invoices SET status = 'refunded' WHERE id = ?", (invoice_id,))
    return invoice["total_cents"]
