"""Portraits on the sheet, dashboard and character selector."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from accounts.models import Membership
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("U608")]


@pytest.fixture
def cast(club, player):
    owner = Membership.objects.get(user=player, club=club)
    set_char = Character.objects.create(
        club=club, owner=owner, name="Aria", portrait="dwarf_1", portrait_color="forest"
    )
    plain = Character.objects.create(club=club, owner=owner, name="Wren")
    return set_char, plain


def _sheet(club, character):
    return reverse("characters:detail", args=[club.slug, character.pk])


def _dashboard(club):
    return reverse("accounts:player_dashboard", kwargs={"club_slug": club.slug})


def _select(client, club, character):
    client.post(reverse("characters:select", args=[club.slug]), {"character": character.pk})


def _get(client, url):
    response = client.get(url)
    assert response.status_code == 200
    return response.content.decode()


def test_sheet_shows_portrait(club, player, cast, login):
    html = _get(login(player), _sheet(club, cast[0]))
    header = html.split('class="wm-sheet-header"', 1)[1].split("</header>", 1)[0]
    assert "wm-portrait--lg wm-portrait--forest" in header
    assert "dwarf_1.svg#art" in header


def test_sheet_without_portrait_shows_initial(club, player, cast, login):
    html = _get(login(player), _sheet(club, cast[1]))
    header = html.split('class="wm-sheet-header"', 1)[1].split("</header>", 1)[0]
    assert "wm-portrait--lg wm-portrait--crimson wm-portrait--initial" in header
    assert "dwarf_1.svg" not in header


def test_dashboard_header_and_switch_menu(club, player, cast, login):
    client = login(player)
    _select(client, club, cast[0])
    html = _get(client, _dashboard(club))
    assert "wm-portrait--lg wm-portrait--forest" in html
    assert "wm-portrait--sm wm-portrait--crimson" in html
    assert "wm-avatar" not in html.split('class="wm-dashboard-header', 1)[1].split("</ul>", 1)[0]


def test_selector_toggle_and_rows(club, player, cast, login):
    client = login(player)
    _select(client, club, cast[0])
    html = _get(client, _dashboard(club))
    assert "d-none d-sm-inline-flex" not in html
    assert html.count("wm-portrait--sm") >= 3


def test_no_character_dashboard_rows(club, player, cast, login, monkeypatch):
    monkeypatch.setattr("accounts.views.dashboard.selected_character", lambda request: None)
    html = _get(login(player), _dashboard(club))
    rows = html.split("list-group-flush", 1)[1]
    assert rows.count("wm-portrait--sm") == 2
    assert "wm-portrait--forest" in rows


def _count(client, url):
    with CaptureQueriesContext(connection) as ctx:
        _get(client, url)
    return len(ctx)


@pytest.mark.parametrize("page", ["sheet", "dashboard"])
def test_portrait_adds_no_queries(club, player, cast, login, page):
    character = cast[1]
    client = login(player)
    _select(client, club, character)
    url = _sheet(club, character) if page == "sheet" else _dashboard(club)
    _get(client, url)
    before = _count(client, url)
    character.portrait = "dwarf_1"
    character.portrait_color = "forest"
    character.save()
    assert _count(client, url) == before


@pytest.mark.story("U813")
@pytest.mark.parametrize("page", ["sheet", "dashboard"])
def test_saved_alias_draws_canonical_portrait(club, player, cast, login, page):
    character = cast[0]
    character.portrait = "dwarf_fighter"
    character.save(update_fields=["portrait"])
    client = login(player)
    _select(client, club, character)
    url = _sheet(club, character) if page == "sheet" else _dashboard(club)
    html = _get(client, url)
    assert "dwarf_1.svg#art" in html
    assert "dwarf_fighter.svg" not in html
