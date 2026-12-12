"""Tests for pet sale pricing (U281, U282)."""

from types import SimpleNamespace

import pytest

from pets.pricing import SaleQuote, sale_quote

pytestmark = [pytest.mark.django_db, pytest.mark.story("U281")]


@pytest.mark.story("U282")
def test_sale_quote_is_frozen_dataclass():
    """SaleQuote is a frozen dataclass with can_sell."""
    quote = SaleQuote(value_cp=1000, percent=50, coins_cp=500, reason="")
    assert quote.value_cp == 1000
    assert quote.percent == 50
    assert quote.coins_cp == 500
    assert quote.reason == ""
    assert quote.can_sell is True
    with pytest.raises(AttributeError):
        quote.coins_cp = 999


def test_sale_quote_rounds_down():
    """sale_quote rounds down with integer math (U281)."""
    assert (
        sale_quote(SimpleNamespace(value_cp=1000), SimpleNamespace(pet_sale_percent=50)).coins_cp
        == 500
    )
    assert (
        sale_quote(SimpleNamespace(value_cp=3), SimpleNamespace(pet_sale_percent=50)).coins_cp == 1
    )
    assert (
        sale_quote(SimpleNamespace(value_cp=999), SimpleNamespace(pet_sale_percent=25)).coins_cp
        == 249
    )


def test_sale_quote_pays_nothing_gives_reason():
    """A sale that pays nothing says why (U281)."""
    quote = sale_quote(SimpleNamespace(value_cp=1), SimpleNamespace(pet_sale_percent=50))
    assert quote.coins_cp == 0
    assert quote.can_sell is False
    assert quote.reason != ""
    assert "less than 1 cp" in quote.reason


def test_sale_quote_zero_percent_reason():
    """Percent 0 gives the 0% reason (U282)."""
    quote = sale_quote(SimpleNamespace(value_cp=1000), SimpleNamespace(pet_sale_percent=0))
    assert quote.coins_cp == 0
    assert quote.can_sell is False
    assert quote.reason == "This club's pet sale rate is 0%, so a sale would pay nothing."


def test_sale_quote_100_percent_pays_value():
    """Percent 100 pays full value with no reason (U282)."""
    quote = sale_quote(SimpleNamespace(value_cp=42), SimpleNamespace(pet_sale_percent=100))
    assert quote.coins_cp == 42
    assert quote.can_sell is True
    assert quote.reason == ""


def test_sale_quote_value_zero():
    """Value 0 pays nothing (U281)."""
    quote = sale_quote(SimpleNamespace(value_cp=0), SimpleNamespace(pet_sale_percent=50))
    assert quote.coins_cp == 0
    assert quote.can_sell is False
    assert quote.reason != ""
