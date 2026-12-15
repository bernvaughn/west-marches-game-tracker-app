"""Tests for picking an item tag color (U361)."""

import pytest
from django.urls import reverse

from items.models import ItemTag
from items.tests.factories import ItemTagFactory
from items.traits import PALETTE, default_color

pytestmark = [pytest.mark.django_db, pytest.mark.story("U361")]


def _edit(club, tag):
    return reverse("items:tag_rename", args=[club.slug, tag.pk])


def _post(client, url, data, user):
    client.force_login(user)
    return client.post(url, data, HTTP_HX_REQUEST="true")


def test_create_with_color(client, club, club_admin):
    url = reverse("items:tag_create", args=[club.slug])
    assert _post(client, url, {"name": "Sword", "color": "red"}, club_admin).status_code == 204
    assert ItemTag.objects.get(club=club, name="Sword").color == "red"


def test_create_without_color_is_default(client, club, club_admin):
    url = reverse("items:tag_create", args=[club.slug])
    _post(client, url, {"name": "Axe"}, club_admin)
    assert ItemTag.objects.get(club=club, name="Axe").color == ""


def test_edit_then_reset(client, club, club_admin):
    tag = ItemTagFactory.create(club, name="Bow")
    _post(client, _edit(club, tag), {"name": "Bow", "color": "blue"}, club_admin)
    tag.refresh_from_db()
    assert tag.color == "blue"
    _post(client, _edit(club, tag), {"name": "Bow", "color": ""}, club_admin)
    tag.refresh_from_db()
    assert tag.color == ""
    assert tag.pill_color == default_color("Bow")


def test_unknown_color_refused(client, club, club_admin):
    tag = ItemTagFactory.create(club, name="Bow")
    resp = _post(client, _edit(club, tag), {"name": "Bow", "color": "black"}, club_admin)
    assert resp.status_code == 400
    tag.refresh_from_db()
    assert tag.color == ""


def test_edit_modal_shows_choices(client, club, club_admin):
    tag = ItemTagFactory.create(club, name="Bow", color="teal")
    client.force_login(club_admin)
    resp = client.get(_edit(club, tag), HTTP_HX_REQUEST="true")
    html = resp.content.decode()
    assert "Edit Bow" in html
    assert html.count('type="radio"') == len(PALETTE) + 1
    label = dict(PALETTE)[default_color("Bow")]
    assert f"Default ({label})" in html
    assert f"wm-trait--{default_color('Bow')}" in html
    assert 'value="teal" id="id_color_' in html or "checked" in html


def test_other_club_admin_gets_404(client, club, other_club, club_admin):
    tag = ItemTagFactory.create(other_club, name="Foreign")
    url = reverse("items:tag_rename", args=[club.slug, tag.pk])
    assert _post(client, url, {"name": "Foreign", "color": "red"}, club_admin).status_code == 404
    tag.refresh_from_db()
    assert tag.color == ""


def test_same_name_in_two_clubs(client, club, other_club, club_admin):
    mine = ItemTagFactory.create(club, name="Weapon")
    theirs = ItemTagFactory.create(other_club, name="Weapon")
    chosen = next(k for k, _ in PALETTE if k != default_color("Weapon"))
    _post(client, _edit(club, mine), {"name": "Weapon", "color": chosen}, club_admin)
    theirs.refresh_from_db()
    assert theirs.color == ""
    assert theirs.pill_color == default_color("Weapon")


def test_list_shows_pill_and_retired_badge(client, club, club_admin):
    ItemTagFactory.create(club, name="Old", color="pink", retired=True)
    client.force_login(club_admin)
    html = client.get(reverse("items:tags", args=[club.slug])).content.decode()
    assert "wm-trait--pink" in html
    assert "Retired" in html
