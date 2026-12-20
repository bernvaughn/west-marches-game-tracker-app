"""Tests for the table sheet: access, content, empty blocks and the print stamp."""

import re

import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from play_tracker import printing
from play_tracker.tests import factories
from play_tracker.tracker import Box, Tracker

pytestmark = pytest.mark.django_db


@pytest.fixture
def wiz(club, player):
    owner = Membership.objects.get(user=player, club=club)
    character = factories.wizard(club, owner)
    character.max_hp = 31
    character.save()
    factories.features_for_each_recharge(character)
    factories.potion(club, character)
    return character


def _url(club, character):
    return reverse("play_tracker:table_sheet", args=[club.slug, character.pk])


@pytest.mark.story("U759")
@pytest.mark.parametrize("who", ["player", "game_master", "club_admin"])
def test_allowed_users_get_the_page(request, login, club, character, who):
    user = request.getfixturevalue(who)
    assert login(user).get(_url(club, character)).status_code == 200


@pytest.mark.story("U759")
def test_other_player_gets_404(login, club, character, other_player):
    client = login(other_player)
    assert client.get(_url(club, character)).status_code == 404
    assert client.post(_url(club, character)).status_code == 404
    character.refresh_from_db()
    assert character.last_printed_at is None


@pytest.mark.story("U759")
def test_wizard_page_shows_every_block(login, club, player, wiz):
    html = login(player).get(_url(club, wiz)).content.decode()
    assert wiz.name in html and "Played by" in html and "Level 5" in html
    assert "Printed" in html and "Max 31" in html and "Speed" in html
    assert re.search(r"attack \+\d+, DC \d+", html)
    assert html.count("wm-ts-slots") >= 1
    for label in ("Short rest", "Long rest", "Dawn", "No recharge"):
        assert f"<h4>{label}</h4>" in html
    assert "Potion of Healing" in html and "wm-ts-hit-dice" in html
    assert html.count("js/print_sheet.js") == 1
    slot_row = re.search(r"1st level</span>(.*?)</p>", html, re.S).group(1)
    assert slot_row.count("wm-ts-circle") == 4


@pytest.mark.story("U759")
def test_plain_character_has_no_optional_blocks(login, club, player, character):
    html = login(player).get(_url(club, character)).content.decode()
    for name in ("wm-ts-slots", "wm-ts-pact", "wm-ts-features", "wm-ts-items"):
        assert f'class="wm-ts-block {name}"' not in html
    assert "wm-ts-notes" in html and "wm-ts-conditions" in html


@pytest.mark.story("U759")
def test_post_stamps_and_get_does_not(login, club, player, character):
    client = login(player)
    client.get(_url(club, character))
    character.refresh_from_db()
    assert character.last_printed_at is None
    assert client.post(_url(club, character)).status_code == 204
    character.refresh_from_db()
    assert character.last_printed_at is not None


@pytest.mark.story("U759")
def test_post_needs_the_csrf_token_from_the_button(club, player, character):
    client = Client(enforce_csrf_checks=True)
    client.force_login(player)
    body = client.get(_url(club, character)).content.decode()
    match = re.search(r'data-print-sheet [^>]*data-csrf-token="([^"]+)"', body)
    assert match
    assert client.post(_url(club, character), HTTP_X_CSRFTOKEN="").status_code == 403
    character.refresh_from_db()
    assert character.last_printed_at is None
    assert client.post(_url(club, character), HTTP_X_CSRFTOKEN=match.group(1)).status_code == 204
    character.refresh_from_db()
    assert character.last_printed_at is not None


@pytest.mark.story("U759")
def test_detail_links_to_table_sheet_without_print_script(login, club, player, character):
    url = reverse("characters:detail", args=[club.slug, character.pk])
    body = login(player).get(url).content.decode()
    assert 'aria-label="Table sheet"' in body and _url(club, character) in body
    assert "js/print_sheet.js" not in body


@pytest.mark.story("U759")
@pytest.mark.story("U796")
def test_sheet_context_drops_empty_groups_and_orders_features():
    def box(key, group, recharge, count=2):
        return Box(key, "x", key, count, recharge, group)

    tracker = Tracker(
        header={},
        reference={},
        max_hp=None,
        boxes=(
            box("a", "features", "dawn"),
            box("b", "features", "short_or_long"),
            box("one", "features", "short_one"),
            box("c", "features", "long"),
        ),
    )
    ctx = printing.sheet_context(tracker, timezone.localdate())
    assert [label for label, _ in ctx["feature_groups"]] == ["Short rest", "Long rest", "Dawn"]
    assert [row["detail"] for row in ctx["feature_groups"][0][1]] == [
        "short or long",
        "one on short, all on long",
    ]
    assert ctx["slots"] == [] and ctx["pact"] is None and ctx["items"] == []
