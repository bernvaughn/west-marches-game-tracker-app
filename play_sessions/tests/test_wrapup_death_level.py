"""Wrap-up: the Mark as dead link on each row, and the level-up line on the done page."""

from datetime import UTC, datetime

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from play_sessions.models import PlayerRSVP, PlaySession, SessionAttendance
from player_characters.life import mark_dead
from player_characters.models import Character

pytestmark = [
    pytest.mark.django_db,
    pytest.mark.story("U1455"),
]


@pytest.fixture
def session(club):
    return PlaySession.objects.create(
        club=club,
        title="Raid",
        starts_at=datetime(2024, 6, 1, 18, 0, tzinfo=UTC),
        ends_at=datetime(2024, 6, 1, 22, 0, tzinfo=UTC),
    )


@pytest.fixture
def cast(club, session, player, other_player):
    chars = []
    for user, name in ((player, "Aria"), (other_player, "Bram")):
        m = Membership.objects.get(user=user, club=club)
        PlayerRSVP.objects.create(session=session, member=m, answer="yes")
        char = Character.objects.create(club=club, owner=m, name=name, level=1)
        SessionAttendance.objects.create(session=session, character=char, played=True)
        chars.append(char)
    return chars


@pytest.fixture
def url(club, session):
    return reverse("play_sessions:wrapup", args=[club.slug, session.pk])


def death_href(club, char):
    return reverse("characters:death", args=[club.slug, char.pk])


def test_gm_sees_a_link_per_row(login, game_master, club, url, cast):
    body = login(game_master).get(url).content.decode()
    assert body.count("data-app-modal") >= 2
    for char in cast:
        assert f'hx-get="{death_href(club, char)}?next=' in body
    assert "Mark as dead" in body


def test_owner_who_is_not_a_gm_sees_only_their_own_link(club, cast, player):
    from types import SimpleNamespace

    from play_sessions.views.wrapup import _mark_dead_flags

    a, b = cast
    form = SimpleNamespace(rows=[SimpleNamespace(character=a), SimpleNamespace(character=b)])
    _mark_dead_flags(form, player, club)
    assert [r.can_mark_dead for r in form.rows] == [True, False]


def test_dead_character_has_no_link(login, game_master, club, url, cast):
    a, _ = cast
    mark_dead(
        a,
        by=Membership.objects.get(user=game_master, club=club),
        died_on=timezone.localdate(),
        note="",
    )
    body = login(game_master).get(url).content.decode()
    assert f'hx-get="{death_href(club, a)}' not in body


def wrap_up(login, game_master, url, cast):
    a, b = cast
    data = {"once_token": "t1", "recap": "ok", f"c{a.pk}-played": "on", f"c{b.pk}-played": "on"}
    for pk in (a.pk, b.pk):
        data[f"items_{pk}-TOTAL_FORMS"] = "0"
        data[f"items_{pk}-INITIAL_FORMS"] = "0"
        data[f"items_{pk}-MIN_NUM_FORMS"] = "0"
        data[f"items_{pk}-MAX_NUM_FORMS"] = "20"
    data[f"c{a.pk}-xp"] = "900"
    client = login(game_master)
    client.post(url, data)
    return client


def test_done_page_lists_level_ups(login, game_master, url, cast):
    a, b = cast
    Character.objects.filter(pk=b.pk).update(xp=6500, level=1)
    client = wrap_up(login, game_master, url, cast)
    body = client.get(url).content.decode()
    assert "Can level up now: Aria (to 3), Bram (to 5)." in body


def test_done_page_skips_dead_and_unleveled(login, game_master, club, url, cast):
    a, b = cast
    Character.objects.filter(pk=b.pk).update(level=None, xp=6500)
    client = wrap_up(login, game_master, url, cast)
    mark_dead(
        a,
        by=Membership.objects.get(user=game_master, club=club),
        died_on=timezone.localdate(),
        note="",
    )
    body = client.get(url).content.decode()
    assert "Can level up now" not in body


@pytest.mark.browser
@pytest.mark.django_db(transaction=True)
def test_link_opens_dialog_and_returns_to_wrapup(club, game_master, session, cast, live_server):
    from django.test import Client
    from playwright.sync_api import expect, sync_playwright

    client = Client()
    client.force_login(game_master)
    cookie = client.cookies["sessionid"].value
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        context.add_cookies([{"name": "sessionid", "value": cookie, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(f"{live_server.url}/c/{club.slug}/sessions/{session.pk}/wrap-up/")
            page.locator("[data-wrapup-fold] > summary").first.click()
            page.get_by_role("link", name="Mark as dead").first.click()
            dialog = page.locator("#app-modal .modal-dialog > .modal-content")
            expect(dialog).to_contain_text("Mark as dead")
            dialog.get_by_role("button", name="Mark as dead").click()
            page.wait_for_url("**/wrap-up/**")
            expect(page.get_by_text("Wrap up this session")).to_be_visible()
        finally:
            browser.close()
