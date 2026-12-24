"""Browser checks: links and the Played box are 44px tall on a phone (``-m browser``)."""

from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from character_build.models import CharacterChoice, DeferredChoice
from character_options.models import CharacterClass, OptionFeature
from play_sessions.models import (
    PlayerRSVP,
    PlaySession,
    SessionAttendance,
    SessionTable,
    TableUpdate,
)
from play_sessions.tables import default_table
from player_characters.models import Character

pytestmark = [pytest.mark.browser, pytest.mark.story("U1065")]

MIN = 43.5
HEIGHTS = """sel => [...document.querySelectorAll(sel)]
  .map(e => [e.textContent.trim().slice(0, 30), e.getBoundingClientRect().height])"""
BOX_TAP = """() => [...document.querySelectorAll('.wm-played-check input')]
  .map(e => parseFloat(getComputedStyle(e, '::after').height))"""


def _check(live_server, user, url, width, check):
    from playwright.sync_api import sync_playwright

    client = Client()
    client.force_login(user)
    sid = client.cookies["sessionid"].value
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            context = browser.new_context(viewport={"width": width, "height": 844})
            context.add_cookies([{"name": "sessionid", "value": sid, "url": live_server.url}])
            page = context.new_page()
            page.goto(live_server.url + url)
            page.wait_for_load_state("networkidle")
            check(page)
        finally:
            browser.close()


def _tall(page, selector, count):
    rows = page.evaluate(HEIGHTS, selector)
    assert len(rows) >= count, (selector, rows)
    assert [r for r in rows if r[1] < MIN] == [], (selector, rows)


def test_roster_links_and_switcher(live_server, club, game_master, transactional_db):
    session = PlaySession.objects.create(club=club, title="Night", starts_at=timezone.now())
    default_table(session)
    ta = SessionTable.objects.create(session=session, gm=game_master)
    owner = Membership.objects.get(user=game_master, club=club)
    c = Character.objects.create(club=club, owner=owner, name="Aria")
    SessionAttendance.objects.create(session=session, character=c, played=True, table=ta)
    url = reverse("play_tracker:roster", args=[club.slug, session.pk]) + f"?table={ta.pk}"

    def check(page):
        _tall(page, ".wm-roster-links a", 5)
        texts = [r[0] for r in page.evaluate(HEIGHTS, ".wm-roster-links a")]
        assert "Back to session" in texts and "Clear" in texts

    _check(live_server, game_master, url, 390, check)


def _update(club, game_master, player, item):
    session = PlaySession.objects.create(
        club=club, title="Night", starts_at=timezone.now() + timedelta(days=1)
    )
    guest = get_user_model().objects.create_user("guest@example.com", "pw", display_name="Guest")
    Membership.objects.create(user=guest, club=club)
    mine = Membership.objects.get(user=player, club=club)
    PlayerRSVP.objects.create(session=session, member=mine, answer="yes")
    aria = Character.objects.create(club=club, owner=mine, name="Aria")
    table = SessionTable.objects.create(session=session, gm=guest, gm_is_guest=True, name="Cellar")
    update = TableUpdate.objects.create(
        table=table,
        source=TableUpdate.Source.GUEST,
        proposed_by=guest,
        payload={
            "played": [aria.pk],
            "characters": [{"character_id": aria.pk, "xp": 300, "items": []}],
            "recap": "They won.",
        },
    )
    return session, update


def test_played_label_on_the_table_update_page(
    live_server, club, game_master, player, item, transactional_db
):
    session, update = _update(club, game_master, player, item)
    url = reverse("play_sessions:table_update", args=[club.slug, session.pk, update.pk])

    def check(page):
        _tall(page, ".wm-played-check", 1)
        _tall(page, ".wm-played-check .form-check-label", 1)
        assert min(page.evaluate(BOX_TAP)) >= MIN
        page.set_viewport_size({"width": 1280, "height": 844})
        rows = page.evaluate(HEIGHTS, ".wm-played-check .form-check-label")
        assert all(r[1] < MIN for r in rows), rows

    _check(live_server, game_master, url, 390, check)


def test_played_label_on_the_wrapup_page(
    live_server, club, game_master, player, item, transactional_db
):
    session, _ = _update(club, game_master, player, item)
    SessionAttendance.objects.create(
        session=session, character=Character.objects.get(name="Aria"), played=True
    )
    url = reverse("play_sessions:wrapup", args=[club.slug, session.pk])

    def check(page):
        _tall(page, ".wm-played-check", 1)
        _tall(page, ".wm-played-check .form-check-label", 1)
        assert min(page.evaluate(BOX_TAP)) >= MIN

    _check(live_server, game_master, url, 390, check)


@pytest.fixture
def cards(club, character):
    cls = CharacterClass.objects.create(club=club, name="Fighter")
    feats = [
        OptionFeature.objects.create(
            club=club,
            character_class=cls,
            name=name,
            level=1,
            choice_kind="skill",
            choice_count=1,
            choice_from=["athletics", "history"],
        )
        for name in ("Skills", "Tools", "Lore")
    ]
    character.class_option = cls
    character.level = 1
    character.setup_open = False
    character.save()
    owner = Membership.objects.get(pk=character.owner_id)
    CharacterChoice.objects.create(
        character=character, feature=feats[0], slot=0, skill="athletics", chosen_by=owner
    )
    DeferredChoice.objects.create(character=character, feature=feats[1], slot=0)
    return feats


def test_deck_decide_later_links(live_server, club, character, player, cards, transactional_db):
    url = reverse("character_build:choices_deck", args=[club.slug, character.pk])
    _check(live_server, player, url, 390, lambda page: _tall(page, ".wm-choice-pile__chips a", 1))


def test_summary_links(live_server, club, character, game_master, cards, transactional_db):
    url = reverse("character_build:choices_done", args=[club.slug, character.pk])

    def check(page):
        _tall(page, ".wm-choices a.wm-deck-link", 2)
        _tall(page, ".wm-choice-list a", 2)

    _check(live_server, game_master, url, 390, check)
