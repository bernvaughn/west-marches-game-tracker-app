import json

import pytest
from django.contrib.messages import get_messages
from django.urls import reverse

from ledger.services import Line, record
from player_characters.junk import junk_rows

pytestmark = [pytest.mark.story("U867"), pytest.mark.django_db]


@pytest.fixture
def owned(character, item):
    record(character, "award", [Line(item=item, quantity=5), Line(coins=100)])
    return character


def junk_url(club, character, item):
    return reverse("characters:junk", args=[club.slug, character.pk, item.pk])


def sheet_url(club, character):
    return reverse("characters:detail", args=[club.slug, character.pk]) + "?tab=inventory"


def test_htmx_save_returns_triggers_and_no_message(club, login, player, owned, item):
    c = login(player)
    r = c.post(junk_url(club, owned, item), {"quantity": "2"}, HTTP_HX_REQUEST="true")
    assert r.status_code == 204
    assert "HX-Redirect" not in r.headers
    trigger = json.loads(r.headers["HX-Trigger"])
    assert trigger["appModalClose"] is True
    assert trigger["sheetInventoryChanged"] is True
    assert trigger["toast"]["type"] == "success"
    assert junk_rows(owned)[0].quantity == 2
    assert list(get_messages(r.wsgi_request)) == []


def test_sheet_refreshes_inventory_section(club, login, player, owned):
    body = login(player).get(reverse("characters:detail", args=[club.slug, owned.pk])).content
    body = body.decode()
    assert 'hx-trigger="sheetInventoryChanged from:body"' in body
    assert 'hx-disinherit="*"' in body
    assert 'id="sheet-junk-value"' in body


def test_plain_save_returns_to_inventory_tab(club, login, player, owned, item):
    r = login(player).post(junk_url(club, owned, item), {"quantity": "1"})
    assert r.status_code == 302 and r.url == sheet_url(club, owned)


def test_safe_next_is_kept(club, login, player, owned, item):
    nxt = sheet_url(club, owned).replace("inventory", "journal")
    r = login(player).post(junk_url(club, owned, item), {"quantity": "1", "next": nxt})
    assert r.url == nxt


def test_unsafe_next_is_rejected(club, login, player, owned, item):
    r = login(player).post(
        junk_url(club, owned, item), {"quantity": "1", "next": "https://evil.example/"}
    )
    assert r.url == sheet_url(club, owned)


def test_modal_carries_next(club, login, player, owned, item):
    body = login(player).get(junk_url(club, owned, item), HTTP_HX_REQUEST="true").content
    assert 'name="next"' in body.decode() and "tab=inventory" in body.decode()


def test_quantity_over_owned_rerenders_modal(club, login, player, owned, item):
    r = login(player).post(junk_url(club, owned, item), {"quantity": "99"}, HTTP_HX_REQUEST="true")
    assert r.status_code == 200 and "modal-header" in r.content.decode()
    assert junk_rows(owned) == ()


def test_locked_inventory_returns_to_inventory_tab(club, login, player, locked_character, item):
    record(locked_character, "award", [Line(item=item, quantity=2)])
    url = junk_url(club, locked_character, item)
    expected = sheet_url(club, locked_character)
    c = login(player)
    assert c.get(url).url == expected
    assert c.post(url, {"quantity": "1"}).url == expected
    r = c.post(url, {"quantity": "1"}, HTTP_HX_REQUEST="true")
    assert r.headers["HX-Redirect"] == expected
