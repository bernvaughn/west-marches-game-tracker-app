"""Tests for the consume flow when an item leaves an empty item behind."""

import json
import re

import pytest
from django.test import Client
from django.urls import reverse

from items.models import Item
from ledger.models import LedgerEntry
from ledger.services import Line, available_items, record
from player_characters.consume import consume_lines

pytestmark = [pytest.mark.django_db]


def consume_url(club, character, item):
    return reverse("characters:player_consume", args=[club.slug, character.pk, item.pk])


def award(character, item, quantity=1, actor=None):
    return record(character, "award", [Line(item=item, quantity=quantity)], actor=actor)


def make_potion(club, vial, qty=1):
    potion = Item.objects.create(
        club=club, name="Healing potion", magic_type="potion", value_cp=5000
    )
    potion.leaves_behind = vial
    potion.leaves_behind_qty = qty
    potion.save()
    return potion


# ---------------------------------------------------------------------------
# consume_lines helper
# ---------------------------------------------------------------------------


def test_consume_lines_without_leftover(club, item):
    lines = consume_lines(item, 3, keep_leftover=True)
    assert lines == [Line(item=item, quantity=-3)]


def test_consume_lines_kept_adds_leftover(club):
    vial = Item.objects.create(club=club, name="Empty vial", value_cp=5)
    potion = make_potion(club, vial, qty=2)
    lines = consume_lines(potion, 3, keep_leftover=True)
    assert lines == [Line(item=potion, quantity=-3), Line(item=vial, quantity=6)]


def test_consume_lines_unticked_adds_nothing(club):
    vial = Item.objects.create(club=club, name="Empty vial", value_cp=5)
    potion = make_potion(club, vial)
    lines = consume_lines(potion, 2, keep_leftover=False)
    assert lines == [Line(item=potion, quantity=-2)]


def test_consume_lines_retired_leftover_adds_nothing(club):
    vial = Item.objects.create(club=club, name="Empty vial", value_cp=5, retired=True)
    potion = make_potion(club, vial)
    lines = consume_lines(potion, 2, keep_leftover=True)
    assert lines == [Line(item=potion, quantity=-2)]


# ---------------------------------------------------------------------------
# View: keep box shown, ticked by default; POST keep / discard
# ---------------------------------------------------------------------------


def test_get_shows_keep_box_ticked(login, player, club, character, club_admin):
    vial = Item.objects.create(club=club, name="Empty vial", value_cp=5)
    potion = make_potion(club, vial)
    award(character, potion, quantity=2, actor=club_admin)
    c = login(player)
    r = c.get(consume_url(club, character, potion), HTTP_HX_REQUEST="true")
    assert r.status_code == 200
    content = r.content.decode()
    assert 'name="keep_leftover"' in content
    assert "checked" in content
    assert "Keep the empty vial" in content


def test_get_no_box_when_item_leaves_nothing(login, player, club, character, club_admin, item):
    award(character, item, quantity=1, actor=club_admin)
    c = login(player)
    r = c.get(consume_url(club, character, item), HTTP_HX_REQUEST="true")
    assert r.status_code == 200
    assert 'name="keep_leftover"' not in r.content.decode()


def test_get_no_box_when_leftover_retired(login, player, club, character, club_admin):
    vial = Item.objects.create(club=club, name="Empty vial", value_cp=5, retired=True)
    potion = make_potion(club, vial)
    award(character, potion, quantity=1, actor=club_admin)
    c = login(player)
    r = c.get(consume_url(club, character, potion), HTTP_HX_REQUEST="true")
    assert r.status_code == 200
    assert 'name="keep_leftover"' not in r.content.decode()


def test_post_kept_adds_leftover_in_same_entry(login, player, club, character, club_admin):
    vial = Item.objects.create(club=club, name="Empty vial", value_cp=5)
    potion = make_potion(club, vial, qty=2)
    award(character, potion, quantity=5, actor=club_admin)
    c = login(player)
    r = c.post(consume_url(club, character, potion), {"quantity": 3, "keep_leftover": "on"})
    assert r.status_code in (200, 302)
    # One ledger entry with two lines: potion -3, vial +6.
    entry = LedgerEntry.objects.filter(character=character, kind="consumed").latest("id")
    lines = list(entry.lines.order_by("id"))
    assert len(lines) == 2
    assert (lines[0].item_id, lines[0].quantity) == (potion.pk, -3)
    assert (lines[1].item_id, lines[1].quantity) == (vial.pk, 6)
    avail = available_items(character)
    assert avail[potion.pk] == 2
    assert avail[vial.pk] == 6


def test_post_unticked_adds_nothing(login, player, club, character, club_admin):
    vial = Item.objects.create(club=club, name="Empty vial", value_cp=5)
    potion = make_potion(club, vial)
    award(character, potion, quantity=5, actor=club_admin)
    c = login(player)
    # A bare POST (no checkbox) means unticked.
    r = c.post(consume_url(club, character, potion), {"quantity": 2})
    assert r.status_code in (200, 302)
    entry = LedgerEntry.objects.filter(character=character, kind="consumed").latest("id")
    assert entry.lines.count() == 1
    avail = available_items(character)
    assert avail[potion.pk] == 3
    assert vial.pk not in avail


def test_post_retired_leftover_adds_nothing(login, player, club, character, club_admin):
    vial = Item.objects.create(club=club, name="Empty vial", value_cp=5, retired=True)
    potion = make_potion(club, vial)
    award(character, potion, quantity=2, actor=club_admin)
    c = login(player)
    r = c.post(consume_url(club, character, potion), {"quantity": 1, "keep_leftover": "on"})
    assert r.status_code in (200, 302)
    entry = LedgerEntry.objects.filter(character=character, kind="consumed").latest("id")
    assert entry.lines.count() == 1
    assert available_items(character).get(vial.pk, 0) == 0


def test_item_without_field_consumes_as_before(login, player, club, character, club_admin, item):
    award(character, item, quantity=4, actor=club_admin)
    c = login(player)
    r = c.post(consume_url(club, character, item), {"quantity": 4, "keep_leftover": "on"})
    assert r.status_code in (200, 302)
    entry = LedgerEntry.objects.filter(character=character, kind="consumed").latest("id")
    assert entry.lines.count() == 1
    assert available_items(character).get(item.pk, 0) == 0


def test_stacked_item_leaves_per_unit(login, player, club, character, club_admin):
    vial = Item.objects.create(club=club, name="Empty vial", value_cp=5)
    arrows = Item.objects.create(
        club=club,
        name="Arrows",
        value_cp=100,
        is_stacked=True,
        unit_name="arrow",
        value_units=20,
    )
    arrows.leaves_behind = vial
    arrows.leaves_behind_qty = 1
    arrows.save()
    award(character, arrows, quantity=50, actor=club_admin)
    c = login(player)
    r = c.post(consume_url(club, character, arrows), {"quantity": 20, "keep_leftover": "on"})
    assert r.status_code in (200, 302)
    entry = LedgerEntry.objects.filter(character=character, kind="consumed").latest("id")
    lines = list(entry.lines.order_by("id"))
    assert (lines[0].item_id, lines[0].quantity) == (arrows.pk, -20)
    assert (lines[1].item_id, lines[1].quantity) == (vial.pk, 20)


def test_locked_character_post_writes_nothing(login, player, club, locked_character, club_admin):
    vial = Item.objects.create(club=club, name="Empty vial", value_cp=5)
    potion = make_potion(club, vial)
    award(locked_character, potion, quantity=2, actor=club_admin)
    before = LedgerEntry.objects.count()
    c = login(player)
    r = c.post(consume_url(club, locked_character, potion), {"quantity": 1, "keep_leftover": "on"})
    assert r.status_code in (200, 302)
    assert LedgerEntry.objects.count() == before
    assert available_items(locked_character)[potion.pk] == 2


def test_insufficient_items_writes_nothing(login, player, club, character, club_admin):
    vial = Item.objects.create(club=club, name="Empty vial", value_cp=5)
    potion = make_potion(club, vial)
    award(character, potion, quantity=1, actor=club_admin)
    before = LedgerEntry.objects.count()
    c = login(player)
    r = c.post(
        consume_url(club, character, potion),
        {"quantity": 5, "keep_leftover": "on"},
        HTTP_HX_REQUEST="true",
    )
    assert r.status_code == 200
    assert LedgerEntry.objects.count() == before
    assert available_items(character).get(vial.pk, 0) == 0


# ---------------------------------------------------------------------------
# Dashboard quick-consume modal shows the box
# ---------------------------------------------------------------------------


def test_dashboard_modal_shows_keep_box(player, club, character):
    vial = Item.objects.create(club=club, name="Empty vial", value_cp=5)
    potion = make_potion(club, vial)
    award(character, potion, quantity=1, actor=player)
    client = Client()
    client.force_login(player)
    url = reverse("accounts:consumable_consume_partial", args=[club.slug, potion.pk])
    r = client.get(url, HTTP_HX_REQUEST="true")
    assert r.status_code == 200
    assert 'name="keep_leftover"' in r.content.decode()


def test_dashboard_modal_no_box_for_plain_item(player, club, character, item):
    item.magic_type = "potion"
    item.save(update_fields=["magic_type"])
    award(character, item, quantity=1, actor=player)
    client = Client()
    client.force_login(player)
    url = reverse("accounts:consumable_consume_partial", args=[club.slug, item.pk])
    r = client.get(url, HTTP_HX_REQUEST="true")
    assert r.status_code == 200
    assert 'name="keep_leftover"' not in r.content.decode()


# ---------------------------------------------------------------------------
# In-place answer from the sheet (U965)
# ---------------------------------------------------------------------------


def sheet_path(club, character):
    return reverse("characters:detail", args=[club.slug, character.pk])


@pytest.mark.story("U965")
def test_htmx_post_from_sheet_answers_in_place(login, player, club, character, item):
    award(character, item, quantity=3)
    c = login(player)
    r = c.post(
        consume_url(club, character, item),
        {"quantity": 1},
        HTTP_HX_REQUEST="true",
        HTTP_HX_CURRENT_URL="http://testserver" + sheet_path(club, character) + "?tab=inventory",
    )
    assert r.status_code == 204
    assert "HX-Redirect" not in r
    trigger = json.loads(r["HX-Trigger"])
    assert trigger["appModalClose"] is True
    assert trigger["sheetInventoryChanged"] is True
    assert trigger["toast"]["message"].startswith("Consumed ")
    url = sheet_path(club, character) + "?tab=inventory"
    page = c.get(url).content.decode()
    assert re.search(rf'id="inventory-row-{item.pk}"\s+data-wm-flash', page)
    assert "data-wm-flash" not in c.get(url).content.decode()


@pytest.mark.story("U965")
@pytest.mark.parametrize("current", [None, "http://testserver/c/demo/"])
def test_htmx_post_from_elsewhere_redirects(login, player, club, character, item, current):
    award(character, item, quantity=3)
    extra = {"HTTP_HX_CURRENT_URL": current} if current else {}
    r = login(player).post(
        consume_url(club, character, item),
        {"quantity": 1},
        HTTP_HX_REQUEST="true",
        **extra,
    )
    assert r.status_code == 204
    assert r["HX-Redirect"] == sheet_path(club, character)


@pytest.mark.story("U965")
def test_plain_post_redirects_with_message(login, player, club, character, item):
    award(character, item, quantity=3)
    r = login(player).post(consume_url(club, character, item), {"quantity": 1})
    assert r.status_code == 302
    assert r.url == sheet_path(club, character)
    assert [str(m) for m in r.wsgi_request._messages][0].startswith("Consumed ")


@pytest.mark.story("U965")
def test_sheet_has_coin_total_oob_and_focus_keys(login, player, club, character, item):
    award(character, item, quantity=1)
    client = login(player)
    overview = client.get(sheet_path(club, character), {"tab": "overview"}).content.decode()
    assert 'id="sheet-coins-total"' in overview
    assert 'hx-trigger="sheetInventoryChanged from:body"' in overview
    assert 'hx-select-oob="#sheet-junk-value"' in overview
    inventory = client.get(sheet_path(club, character), {"tab": "inventory"}).content.decode()
    assert f'data-wm-focus-key="inventory-actions-{item.pk}"' in inventory
