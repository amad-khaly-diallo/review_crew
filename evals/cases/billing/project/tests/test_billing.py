import pytest

from accounts import hash_password, verify_password
from customers import add_customer, search_customers
from exports import read_export, save_export
from invoices import InvoiceError, add_line, create_invoice, get_invoice, list_invoices, mark_paid
from pricing import line_total, load_tax_percent
from webhooks import is_authentic, sign


@pytest.fixture
def customer_id(connection):
    return add_customer(connection, "Ada", "ada@example.com")


def test_search_customers(connection, customer_id):
    add_customer(connection, "Bob", "bob@example.com")
    assert [row["name"] for row in search_customers(connection, "Ad")] == ["Ada"]


def test_create_invoice_adds_up_the_lines(connection, customer_id):
    lines = add_line("Hosting", 1500, [])
    add_line("Support", 500, lines)
    invoice_id = create_invoice(connection, customer_id, lines)
    assert get_invoice(connection, invoice_id)["total_cents"] == 2000


def test_add_line_rejects_a_zero_amount():
    with pytest.raises(InvoiceError):
        add_line("Free", 0, [])


def test_create_invoice_needs_a_line(connection, customer_id):
    with pytest.raises(InvoiceError):
        create_invoice(connection, customer_id, [])


def test_list_invoices_returns_one_page(connection, customer_id):
    for _ in range(5):
        create_invoice(connection, customer_id, [{"label": "Hosting", "amount_cents": 100}])
    assert len(list_invoices(connection, page=1, size=2)) == 2


def test_list_invoices_rejects_page_zero(connection):
    with pytest.raises(InvoiceError):
        list_invoices(connection, page=0)


def test_an_invoice_is_paid_once(connection, customer_id):
    invoice_id = create_invoice(connection, customer_id, [{"label": "Hosting", "amount_cents": 100}])
    mark_paid(connection, invoice_id)
    assert get_invoice(connection, invoice_id)["status"] == "paid"
    with pytest.raises(InvoiceError):
        mark_paid(connection, invoice_id)


def test_get_unknown_invoice(connection):
    with pytest.raises(InvoiceError):
        get_invoice(connection, 99)


@pytest.mark.parametrize(("quantity", "expected"), [(1, 100), (5, 500), (20, 1700)])
def test_line_total(quantity, expected):
    assert line_total(100, quantity) == expected


def test_load_tax_percent(tmp_path):
    rates = tmp_path / "rates.json"
    rates.write_text('{"FR": 20}')
    assert load_tax_percent(rates, "FR") == 20


def test_password_round_trip():
    stored = hash_password("correct horse")
    assert verify_password("correct horse", stored)
    assert not verify_password("wrong", stored)


def test_webhook_signature():
    assert is_authentic(b"paid", sign(b"paid"))
    assert not is_authentic(b"paid", sign(b"other"))


def test_export_round_trip(tmp_path):
    save_export(tmp_path, "march.csv", "id,total")
    assert read_export(tmp_path, "march.csv") == "id,total"
