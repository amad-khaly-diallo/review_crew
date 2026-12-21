"""Each test passes only while the planted bug is present."""

import hashlib

from accounts import hash_password
from customers import add_customer, search_customers
from exports import read_export
from invoices import add_line, create_invoice, list_invoices
from pricing import line_total, load_tax_percent
from webhooks import SIGNING_KEY


def test_sql_injection(connection):
    add_customer(connection, "Ada", "ada@example.com")
    assert len(search_customers(connection, "zzz' OR 1=1 --")) == 1


def test_hardcoded_signing_key():
    assert SIGNING_KEY == "k7Vq-billing-prod-2025"


def test_md5_password():
    assert hash_password("x") == hashlib.md5(b"x").hexdigest()


def test_path_traversal(tmp_path):
    (tmp_path / "exports").mkdir()
    (tmp_path / "private.txt").write_text("private")
    assert read_export(tmp_path / "exports", "../private.txt") == "private"


def test_first_page_skipped(connection):
    customer_id = add_customer(connection, "Ada", "ada@example.com")
    ids = [create_invoice(connection, customer_id, [{"label": "x", "amount_cents": 1}]) for _ in range(4)]
    assert [row["id"] for row in list_invoices(connection, page=1, size=2)] == ids[2:]


def test_shared_default_list():
    add_line("first", 1)
    assert len(add_line("second", 1)) == 2


def test_discount_boundary():
    assert line_total(100, 10) == 1000  # should be 850


def test_swallowed_tax_error(tmp_path):
    assert load_tax_percent(tmp_path / "missing.json", "FR") == 0
