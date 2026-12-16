import pytest
from django.urls import reverse

from ledger.services import InsufficientFunds, Line, coin_balance, item_quantities, record
from tests.html_utils import visible_text

pytestmark = [pytest.mark.story("U522"), pytest.mark.django_db]


def test_goal_gift_lowers_balances(character, item):
    record(character, "award", [Line(coins=500), Line(item=item, quantity=2)])
    record(character, "goal_gift", [Line(coins=-200), Line(item=item, quantity=-1)])
    assert coin_balance(character) == 300
    assert item_quantities(character) == {item.pk: 1}


def test_goal_gift_shows_in_history(login, player, club, character, item):
    record(character, "award", [Line(coins=500)])
    record(character, "goal_gift", [Line(coins=-200)])
    url = reverse("ledger:character_history", args=[club.slug, character.pk])
    response = login(player).get(url)
    assert response.status_code == 200
    assert "Club goal gift" in visible_text(response.content.decode())


def test_goal_gift_above_balance_is_refused(character):
    record(character, "award", [Line(coins=100)])
    with pytest.raises(InsufficientFunds):
        record(character, "goal_gift", [Line(coins=-200)])
    assert coin_balance(character) == 100
