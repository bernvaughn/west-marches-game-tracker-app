"""A stall sale gives the seller one notice, grouped over 10 minutes."""

from datetime import timedelta
from unittest import mock

import pytest
from django.utils import timezone

from accounts.models import Membership
from conftest import _member
from items.models import Item
from ledger.services import InsufficientFunds, Line, record
from player_characters.models import Character, JunkMark
from player_characters.player_shop import buy_from
from player_characters.stall_notices import open_sale_notice
from player_items.models import PlayerNotice

pytestmark = [pytest.mark.story("U1532"), pytest.mark.django_db]


@pytest.fixture
def rope(club):
    return Item.objects.create(club=club, name="Rope", value_cp=100)


@pytest.fixture
def lamp(club):
    return Item.objects.create(club=club, name="Lantern", value_cp=50)


def _stock(character, item, qty):
    record(character, "award", [Line(item=item, quantity=qty)])
    JunkMark.objects.create(character=character, item=item, quantity=qty)
    character.shop_open = True
    character.save()


def _notices(character):
    return list(PlayerNotice.objects.filter(membership=character.owner))


def test_one_sale_makes_one_notice(character, other_character, other_player, rope):
    _stock(character, rope, 5)
    record(other_character, "award", [Line(coins=500)])
    buy_from(other_character, character, rope, 2, actor=other_player)
    (notice,) = _notices(character)
    assert notice.kind == "stall_sale"
    assert notice.character == character
    assert notice.text == (
        f"{other_character.name} bought 2 × Rope from {character.name}'s stall for 2 gp. "
        f"{character.name} now has 2 gp."
    )


def test_sales_in_window_share_one_notice(
    club, character, other_character, other_player, rope, lamp
):
    cora_user = _member(club, "cora@example.com", "Cora")
    cora = Character.objects.create(
        club=club, name="Cora", owner=Membership.objects.get(user=cora_user, club=club)
    )
    _stock(character, rope, 5)
    _stock(character, lamp, 1)
    record(other_character, "award", [Line(coins=500)])
    record(cora, "award", [Line(coins=500)])
    start = timezone.now()
    with mock.patch("django.utils.timezone.now", return_value=start):
        buy_from(other_character, character, rope, 2, actor=other_player)
    with mock.patch("django.utils.timezone.now", return_value=start + timedelta(minutes=9)):
        buy_from(cora, character, lamp, 1, actor=other_player)
    (notice,) = _notices(character)
    assert notice.text == (
        f"Sales from {character.name}'s stall: {other_character.name} bought 2 × Rope for 2 gp; "
        f"Cora bought 1 × Lantern for 5 sp. Total: 2 gp 5 sp. {character.name} now has 2 gp 5 sp."
    )


def test_sale_after_window_or_dismiss_starts_new_notice(
    character, other_character, other_player, rope
):
    _stock(character, rope, 5)
    record(other_character, "award", [Line(coins=500)])
    start = timezone.now()
    with mock.patch("django.utils.timezone.now", return_value=start):
        buy_from(other_character, character, rope, 1, actor=other_player)
    with mock.patch("django.utils.timezone.now", return_value=start + timedelta(minutes=11)):
        buy_from(other_character, character, rope, 1, actor=other_player)
    assert len(_notices(character)) == 2
    newest = PlayerNotice.objects.filter(membership=character.owner).first()
    with mock.patch("django.utils.timezone.now", return_value=start + timedelta(minutes=12)):
        newest.dismiss()
        buy_from(other_character, character, rope, 1, actor=other_player)
    assert len(_notices(character)) == 3


def test_failed_purchase_makes_no_notice(character, other_character, other_player, rope):
    _stock(character, rope, 5)
    with pytest.raises(InsufficientFunds):
        buy_from(other_character, character, rope, 1, actor=other_player)
    assert PlayerNotice.objects.count() == 0


def test_seller_without_owner_makes_no_notice(character, other_character, other_player, rope):
    _stock(character, rope, 5)
    record(other_character, "award", [Line(coins=500)])
    assert open_sale_notice(Character(club=character.club, name="Ghost")) is None
    assert PlayerNotice.objects.count() == 0
