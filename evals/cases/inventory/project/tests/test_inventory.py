import pytest

from inventory import InventoryError, add_product, connect, get_quantity, low_stock, receive, ship


@pytest.fixture
def shop():
    connection = connect(":memory:")
    add_product(connection, "PEN", "Blue pen")
    yield connection
    connection.close()


def test_data_survives_a_reconnection(tmp_path):
    path = str(tmp_path / "shop.db")
    first = connect(path)
    add_product(first, "PEN", "Blue pen")
    first.close()
    second = connect(path)
    assert get_quantity(second, "PEN") == 0
    second.close()


def test_new_product_has_no_stock(shop):
    assert get_quantity(shop, "PEN") == 0


@pytest.mark.parametrize(("sku", "name"), [("", "Blue pen"), ("INK", "")])
def test_product_needs_a_sku_and_a_name(shop, sku, name):
    with pytest.raises(InventoryError, match="needs a SKU"):
        add_product(shop, sku, name)


def test_duplicate_product_is_rejected(shop):
    with pytest.raises(InventoryError, match="already exists"):
        add_product(shop, "PEN", "Red pen")


def test_receive_then_ship(shop):
    receive(shop, "PEN", 10)
    ship(shop, "PEN", 4)
    assert get_quantity(shop, "PEN") == 6


def test_the_whole_stock_can_be_shipped(shop):
    receive(shop, "PEN", 3)
    ship(shop, "PEN", 3)
    assert get_quantity(shop, "PEN") == 0


def test_shipping_too_much_changes_nothing(shop):
    receive(shop, "PEN", 3)
    with pytest.raises(InventoryError, match="3 in stock"):
        ship(shop, "PEN", 4)
    assert get_quantity(shop, "PEN") == 3


@pytest.mark.parametrize("move", [receive, ship])
@pytest.mark.parametrize("units", [0, -1])
def test_units_must_be_positive(shop, move, units):
    with pytest.raises(InventoryError, match="must be positive"):
        move(shop, "PEN", units)


@pytest.mark.parametrize("move", [receive, ship])
def test_unknown_product_cannot_move(shop, move):
    with pytest.raises(InventoryError, match="Unknown product"):
        move(shop, "INK", 1)


def test_quantity_of_an_unknown_product(shop):
    with pytest.raises(InventoryError, match="Unknown product"):
        get_quantity(shop, "INK")


def test_low_stock_includes_the_threshold(shop):
    for sku, units in [("INK", 5), ("CAP", 6)]:
        add_product(shop, sku, sku)
        receive(shop, sku, units)
    assert low_stock(shop, 5) == ["INK", "PEN"]
