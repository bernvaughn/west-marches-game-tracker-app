"""U879: converting an SRD item to stacked sets the "SRD, edited" mark.

convert_seeded_bundles is a catch-up for old seeded rows, so it must not
set the mark.
"""

from io import StringIO

import pytest
from django.core.management import call_command
from django.urls import reverse

from items.models import Item
from items.services import convert_to_stacked

pytestmark = [pytest.mark.story("U879"), pytest.mark.django_db]


def url(name, club, *args):
    return reverse(f"items:{name}", args=[club.slug, *args])


def _srd_item(club, name="Rope", **kw):
    kw.setdefault("value_cp", 100)
    return Item.objects.create(club=club, name=name, is_srd=True, **kw)


# ---------------------------------------------------------------------------
# Item page path
# ---------------------------------------------------------------------------


def test_item_convert_view_sets_srd_edited(login, club_admin, club):
    item = _srd_item(club)
    c = login(club_admin)
    r = c.post(
        url("convert", club, item.pk),
        {"confirm": "1", "unit_name": "ft", "factor": "2"},
        follow=True,
    )
    assert r.status_code == 200
    item.refresh_from_db()
    assert item.is_stacked
    assert item.srd_edited


def test_item_convert_view_plain_item_keeps_mark_off(login, club_admin, club):
    item = Item.objects.create(club=club, name="Rope", value_cp=100)
    c = login(club_admin)
    r = c.post(
        url("convert", club, item.pk),
        {"confirm": "1", "unit_name": "ft", "factor": "2"},
        follow=True,
    )
    assert r.status_code == 200
    item.refresh_from_db()
    assert item.is_stacked
    assert not item.srd_edited


# ---------------------------------------------------------------------------
# Admin path
# ---------------------------------------------------------------------------


def test_admin_convert_view_sets_srd_edited(login, site_admin, club):
    item = _srd_item(club)
    c = login(site_admin)
    r = c.post(
        reverse("admin:items_item_convert", args=[item.pk]),
        {"unit_name": "ft", "factor": "4"},
    )
    assert r.status_code == 302
    item.refresh_from_db()
    assert item.is_stacked
    assert item.srd_edited


# ---------------------------------------------------------------------------
# Management command
# ---------------------------------------------------------------------------


def test_convert_to_stacked_command_sets_srd_edited(club):
    item = _srd_item(club)
    call_command(
        "convert_to_stacked",
        "--club",
        club.slug,
        "--item",
        str(item.pk),
        "--unit-name",
        "ft",
        "--factor",
        "2",
        stdout=StringIO(),
    )
    item.refresh_from_db()
    assert item.is_stacked
    assert item.srd_edited


def test_convert_to_stacked_default_flag_keeps_mark_off(club):
    item = _srd_item(club)
    convert_to_stacked(item, 2, "ft")
    item.refresh_from_db()
    assert item.is_stacked
    assert not item.srd_edited


# ---------------------------------------------------------------------------
# convert_seeded_bundles must not set the mark
# ---------------------------------------------------------------------------


def test_convert_seeded_bundles_does_not_set_srd_edited(club):
    item = _srd_item(club, name="Arrows (20)")
    call_command(
        "convert_seeded_bundles",
        "--club",
        club.slug,
        "--apply",
        stdout=StringIO(),
    )
    item.refresh_from_db()
    assert item.is_stacked
    assert not item.srd_edited
