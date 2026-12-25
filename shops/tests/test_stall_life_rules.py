"""A dead or archived character cannot sell, and its stall closes (U1392)."""

import pytest
from django.urls import reverse

from accounts.models import Membership
from ledger.services import Line, record
from player_characters import life
from player_characters.models import Character, JunkMark

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1392")]


@pytest.fixture
def stall(club, player, item):
    owner = Membership.objects.get(user=player, club=club)
    seller = Character.objects.create(club=club, owner=owner, name="Borin", shop_open=True)
    record(seller, "award", [Line(item=item, quantity=2)])
    JunkMark.objects.create(character=seller, item=item, quantity=2)
    return seller, owner


def test_mark_dead_closes_stall_and_clears_junk(stall):
    seller, owner = stall
    life.mark_dead(seller, by=owner)
    seller.refresh_from_db()
    assert seller.shop_open is False
    assert not JunkMark.objects.filter(character=seller).exists()


def test_archive_closes_stall_and_clears_junk(stall):
    seller, owner = stall
    life.archive(seller, by=owner)
    seller.refresh_from_db()
    assert seller.shop_open is False
    assert not JunkMark.objects.filter(character=seller).exists()


@pytest.mark.parametrize("how", ["dead", "archived"])
def test_stall_page_is_not_found_for_the_owner_too(login, club, player, stall, how):
    seller, owner = stall
    # Reopen by hand: the page must still refuse, whatever the stored flags say.
    if how == "dead":
        Character.objects.filter(pk=seller.pk).update(died_on="2024-01-05", shop_open=True)
    else:
        Character.objects.filter(pk=seller.pk).update(
            archived_at="2024-01-05T00:00:00Z", shop_open=True
        )
    url = reverse("shops:player_shop", args=[club.slug, seller.pk])
    assert login(player).get(url).status_code == 404


def test_dead_stall_is_not_in_where_to_buy(login, club, player, other_player, stall, item):
    seller, _ = stall
    Character.objects.filter(pk=seller.pk).update(died_on="2024-01-05", shop_open=True)
    url = reverse("items:where_to_buy", args=[club.slug, item.pk])
    stall_url = reverse("shops:player_shop", args=[club.slug, seller.pk])
    assert stall_url not in login(other_player).get(url).content.decode()


def test_undo_death_does_not_reopen_stall(stall):
    seller, owner = stall
    life.mark_dead(seller, by=owner)
    life.undo_death(seller, by=owner)
    seller.refresh_from_db()
    assert seller.shop_open is False
