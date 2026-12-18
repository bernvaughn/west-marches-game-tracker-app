"""One look F1: sheet dates, print buttons and empty lists on the character pages."""

import datetime

import pytest
from django.urls import reverse
from django.utils import timezone

from player_characters.models import Character

pytestmark = pytest.mark.django_db

WHEN = timezone.make_aware(datetime.datetime(2026, 12, 18, 9, 5))


def _get(client, name, *args):
    r = client.get(reverse(f"characters:{name}", args=args))
    assert r.status_code == 200
    return r.content.decode()


@pytest.mark.story("U640")
def test_sheet_marked_done_date_uses_site_format(login, club, player, character):
    character.starting_items_marked_done_at = WHEN
    character.starting_items_marked_done_by = player
    character.save()
    body = _get(login(player), "detail", club.slug, character.pk)
    assert "on 18 Dec 2026." in body
    assert "Dec 18, 2026" not in body


@pytest.mark.story("U640")
def test_death_reason_uses_site_format(character):
    from player_characters.life import buy_block_reason

    character.died_on = datetime.date(2026, 11, 14)
    character.save()
    assert buy_block_reason(character) == "Aria died on 14 Nov 2026"


@pytest.mark.story("U640")
def test_session_pack_footer_date(login, club, player, funded):
    body = _get(login(player), "print_session_pack", club.slug, funded.pk)
    from django.utils.formats import date_format

    assert f"Printed {date_format(timezone.localdate(), 'DATE_FORMAT')}" in body


@pytest.mark.story("U644")
def test_print_pages_have_one_shared_print_button(login, club, player, funded, item):
    c = login(player)
    item_url = (
        reverse("characters:print_item", args=[club.slug, funded.pk, item.pk]) + "?layout=full"
    )
    assert c.get(item_url).content.decode().count("wm-print-btn") == 1
    pages = {
        "print_items": [club.slug, funded.pk],
        "print_session_pack": [club.slug, funded.pk],
    }
    for name, args in pages.items():
        body = _get(c, name, *args)
        assert body.count("wm-print-btn") == 1, name
    slips = c.get(reverse("characters:slips_print", args=[club.slug]) + f"?characters={funded.pk}")
    assert slips.content.decode().count("wm-print-btn") == 1
    assert "data-wm-print" in c.get(item_url).content.decode()
    assert 'type="submit" class="btn btn-primary wm-print-btn"' in _get(
        c, "print_items", club.slug, funded.pk
    )


@pytest.mark.story("U660")
def test_empty_sheet_lists_show_dashed_panel(login, club, player, character):
    body = _get(login(player), "detail", club.slug, character.pk)
    assert body.count("wm-empty--compact") >= 3
    assert "No description yet." in body
    assert "No ledger entries yet." in body


@pytest.mark.story("U660")
def test_adjust_and_bulk_award_without_parcels(login, club, game_master, character):
    c = login(game_master)
    for body in (
        _get(c, "adjust", club.slug, character.pk),
        _get(c, "bulk_award", club.slug),
    ):
        assert "wm-empty" in body
        assert "Make a loot parcel" in body


@pytest.mark.story("U660")
def test_bulk_award_without_characters(login, club, game_master):
    Character.objects.filter(club=club).delete()
    body = _get(login(game_master), "bulk_award", club.slug)
    assert "No characters in this club yet." in body
