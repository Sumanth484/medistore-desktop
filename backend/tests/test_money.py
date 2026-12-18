from decimal import Decimal

import pytest

from app.common.money import format_rupees, paise_to_rupees, rupees_to_paise


def test_rupees_to_paise_accepts_str_and_decimal() -> None:
    assert rupees_to_paise("12.50") == 1250
    assert rupees_to_paise("12.5") == 1250
    assert rupees_to_paise("12") == 1200
    assert rupees_to_paise("0.01") == 1
    assert rupees_to_paise("-5.25") == -525
    assert rupees_to_paise(Decimal("19.99")) == 1999
    assert rupees_to_paise(Decimal("19.990")) == 1999


def test_rupees_to_paise_rejects_float_and_bad_values() -> None:
    with pytest.raises(TypeError):
        rupees_to_paise(12.5)
    with pytest.raises(ValueError):
        rupees_to_paise("12.345")
    with pytest.raises(ValueError):
        rupees_to_paise("abc")
    with pytest.raises(ValueError):
        rupees_to_paise("NaN")


def test_paise_to_rupees_and_format() -> None:
    assert paise_to_rupees(1250) == Decimal("12.50")
    assert paise_to_rupees(-525) == Decimal("-5.25")
    assert paise_to_rupees(0) == Decimal("0.00")
    assert format_rupees(1250) == "12.50"
    assert format_rupees(-525) == "-5.25"
    assert format_rupees(1) == "0.01"


def test_paise_must_be_integer() -> None:
    with pytest.raises(TypeError):
        paise_to_rupees(12.5)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        paise_to_rupees(True)
