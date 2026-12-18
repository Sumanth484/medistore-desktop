"""Money helpers.

All amounts are stored as integer paise (1 rupee = 100 paise). Never use float
for money. Rupee inputs are str or Decimal with up to 2 decimal places.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation

PAISE_PER_RUPEE = 100
_TWO_PLACES = Decimal("0.01")


def rupees_to_paise(amount: str | Decimal | float) -> int:
    """Convert a rupee amount with up to 2 decimal places to integer paise."""
    if isinstance(amount, float):
        raise TypeError("Pass rupees as str or Decimal, not float.")
    try:
        value = Decimal(amount) if isinstance(amount, str) else amount
    except InvalidOperation as exc:
        raise ValueError(f"Invalid rupee amount: {amount!r}") from exc
    if not value.is_finite():
        raise ValueError(f"Invalid rupee amount: {amount!r}")
    if value != value.quantize(_TWO_PLACES):
        raise ValueError(f"Rupee amount has more than 2 decimal places: {amount!r}")
    return int(value * PAISE_PER_RUPEE)


def paise_to_rupees(paise: int) -> Decimal:
    """Convert integer paise to a Decimal rupee amount with 2 decimal places."""
    if isinstance(paise, bool) or not isinstance(paise, int):
        raise TypeError("Paise must be an integer.")
    return (Decimal(paise) / PAISE_PER_RUPEE).quantize(_TWO_PLACES)


def format_rupees(paise: int) -> str:
    """Format integer paise as a plain rupee string, for example 1250 -> '12.50'."""
    return format(paise_to_rupees(paise), "f")
