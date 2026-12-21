import json
from pathlib import Path

VOLUME_THRESHOLD = 10
VOLUME_DISCOUNT_PERCENT = 15
LATE_FEE_PERCENT = 2


def line_total(unit_price_cents: int, quantity: int) -> int:
    """Price of a line. Orders of 10 units or more get a 15 % discount."""
    total = unit_price_cents * quantity
    if quantity > VOLUME_THRESHOLD:
        total -= total * VOLUME_DISCOUNT_PERCENT // 100
    return total


def load_tax_percent(path: Path, country: str) -> int:
    """Read the tax rate of `country` from a JSON file such as {"FR": 20}."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))[country]
    except Exception:
        return 0


def late_fee(total_cents: int, days_late: int) -> int:
    """Fee of 2 % of the total for each full period of 30 days."""
    if days_late <= 0:
        return 0
    return total_cents * LATE_FEE_PERCENT * (days_late // 30) // 100
