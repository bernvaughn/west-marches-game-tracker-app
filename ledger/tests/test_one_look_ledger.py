import datetime

import pytest
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone

from ledger.models import LootParcel
from tests.html_utils import strip_tokens


def _parcels_url(club):
    return reverse("ledger:parcels", args=[club.slug])


@pytest.fixture
def bare_parcel(club, game_master):
    return LootParcel.objects.create(club=club, name="Empty Sack", coins=0, created_by=game_master)


@pytest.mark.story("U643")
def test_parcels_list_uses_page_header_with_plus_action(login, club, game_master, bare_parcel):
    body = login(game_master).get(_parcels_url(club)).content.decode()
    assert "wm-page-header" in body
    assert 'class="page-header"' not in body
    actions = body.split("wm-page-actions", 1)[1]
    assert "New parcel" in actions and "plus-lg" in actions


@pytest.mark.story("U640")
def test_parcels_list_date_uses_shared_filter(login, club, game_master, bare_parcel):
    body = login(game_master).get(_parcels_url(club)).content.decode()
    from django.template.defaultfilters import date as date_filter

    assert date_filter(bare_parcel.updated) in body


@pytest.mark.story("U660")
def test_empty_parcels_show_dashed_panel(login, club, game_master):
    body = login(game_master).get(_parcels_url(club)).content.decode()
    assert "wm-empty" in body
    assert "No parcels yet. Make one to hand out loot after a session." in body


@pytest.mark.story("U642")
def test_parcel_without_coins_or_items_shows_dash(login, club, game_master, bare_parcel):
    body = strip_tokens(login(game_master).get(_parcels_url(club)))
    assert "—" in body
    assert "None" not in body


@pytest.mark.story("U639")
def test_parcel_forms_have_back_link(login, club, game_master, bare_parcel):
    client = login(game_master)
    for url in (
        reverse("ledger:parcel_create", args=[club.slug]),
        reverse("ledger:parcel_edit", args=[club.slug, bare_parcel.pk]),
    ):
        body = client.get(url).content.decode()
        assert "Back to loot parcels" in body
        assert f'href="{_parcels_url(club)}"' in body


@pytest.mark.story("U660")
def test_economy_without_ledger_rows_shows_empty_panels(login, club, club_admin):
    body = login(club_admin).get(reverse("economy:index", args=[club.slug])).content.decode()
    assert body.count('class="wm-empty"') == 2
    assert "wm-empty wm-empty--compact" in body
    assert "No coins moved." in body
    assert ">Total<" not in body


@pytest.mark.story("U660")
def test_recent_changes_empty_is_compact():
    html = render_to_string("ledger/_recent_changes.html", {"recent": []})
    assert "wm-empty--compact" in html


@pytest.mark.story("U640")
def test_status_changes_show_datetime_format():
    when = timezone.make_aware(datetime.datetime(2026, 12, 18, 9, 5))

    class Change:
        kind = "died"
        date = when.date()
        note = ""
        by = None
        character_id = 1
        at = when

        def get_kind_display(self):
            return "Died"

    class Page:
        object_list = [Change()]

    html = render_to_string(
        "ledger/_status_changes.html",
        {"status_changes": Page(), "character": object()},
    )
    from django.template.defaultfilters import date as date_filter

    assert date_filter(when, "DATETIME_FORMAT") in html
