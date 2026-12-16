"""Tests for the Classes page, the level history and the sheet header."""

from datetime import date

import pytest
from django.core.management import call_command
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from character_options.models import CharacterClass
from player_characters.models import Character, CharacterAddedClass, CharacterLevelChange

pytestmark = pytest.mark.django_db


@pytest.fixture
def wizard(club):
    return CharacterClass.objects.create(club=club, name="Wizard")


@pytest.fixture
def rogue(club):
    return CharacterClass.objects.create(club=club, name="Rogue")


@pytest.fixture
def fighter3(character, char_class):
    character.class_option = char_class
    character.char_class = "Fighter"
    character.level = 3
    character.save()
    return character


@pytest.fixture
def multi(fighter3, wizard):
    CharacterAddedClass.objects.create(character=fighter3, character_class=wizard, levels=2)
    fighter3.level = 5
    fighter3.save()
    return fighter3


def url(club, character):
    return reverse("characters:classes", args=[club.slug, character.pk])


def detail(club, character):
    return reverse("characters:detail", args=[club.slug, character.pk])


def post(client, club, character, **data):
    return client.post(url(club, character), data)


@pytest.mark.story("U350")
@pytest.mark.story("U351")
def test_gm_moves_a_level_and_history_shows_it(club, login, game_master, multi, wizard):
    client = login(game_master)
    response = post(
        client,
        club,
        multi,
        level_first=4,
        **{f"level_{wizard.pk}": 1},
        note="Fix the split",
    )
    assert response.status_code == 302
    page = client.get(url(club, multi)).content.decode()
    assert "Corrected" in page
    assert "GM" in page
    assert "Fighter 3 / Wizard 2" in page
    assert "Fighter 4 / Wizard 1" in page
    assert "Fix the split" in page
    assert CharacterLevelChange.objects.filter(character=multi).count() == 1


@pytest.mark.story("U350")
def test_owner_adds_a_class_and_removes_it(club, login, player, fighter3, rogue):
    client = login(player)
    assert "Add a class" in client.get(url(club, fighter3)).content.decode()
    assert (
        post(client, club, fighter3, level_first=3, add_class=rogue.pk, add_level=1).status_code
        == 302
    )
    fighter3.refresh_from_db()
    assert fighter3.level == 4
    assert fighter3.class_summary == "Fighter 3 / Rogue 1"
    post(client, club, fighter3, level_first=3, **{f"level_{rogue.pk}": 0})
    fighter3.refresh_from_db()
    assert fighter3.level == 3
    assert not fighter3.added_classes.exists()


@pytest.mark.story("U356")
def test_switch_off_hides_add_a_class(club, club_features_off, login, player, fighter3, rogue):
    club_features_off(club, "multiclassing")
    client = login(player)
    page = client.get(url(club, fighter3)).content.decode()
    assert "Add a class" not in page
    assert "turned multiclassing off" in page
    post(client, club, fighter3, level_first=3, add_class=rogue.pk, add_level=1)
    fighter3.refresh_from_db()
    assert fighter3.level == 3
    assert not fighter3.added_classes.exists()


@pytest.mark.story("U356")
def test_switch_off_still_saves_existing_levels(
    club, club_features_off, login, player, multi, wizard
):
    club_features_off(club, "multiclassing")
    post(login(player), club, multi, level_first=3, **{f"level_{wizard.pk}": 1})
    multi.refresh_from_db()
    assert multi.level == 4


@pytest.mark.story("U350")
def test_first_class_below_one_is_refused(club, login, player, fighter3):
    response = post(login(player), club, fighter3, level_first=0)
    assert response.status_code == 400
    assert not CharacterLevelChange.objects.exists()
    response = post(login(player), club, fighter3, level_first=3, note="x" * 201)
    assert response.status_code == 400
    assert not CharacterLevelChange.objects.exists()


@pytest.mark.story("U350")
def test_total_over_twenty_shows_the_service_error(club, login, player, multi, wizard):
    response = post(login(player), club, multi, level_first=20, **{f"level_{wizard.pk}": 5})
    assert response.status_code == 400
    assert "total level must be from 1 to 20" in response.content.decode()


@pytest.mark.story("U350")
@pytest.mark.parametrize("state", ["dead", "archived"])
def test_owner_of_a_dead_or_archived_character_is_read_only(
    club, login, player, game_master, fighter3, state
):
    if state == "dead":
        fighter3.died_on = date(2025, 1, 1)
    else:
        fighter3.archived_at = timezone.now()
    fighter3.save()
    client = login(player)
    response = client.get(url(club, fighter3))
    assert response.status_code == 200
    assert b"<form" not in response.content.split(b"Level history")[0].split(b"<main")[-1]
    assert post(client, club, fighter3, level_first=2).status_code == 403
    assert post(login(game_master), club, fighter3, level_first=2).status_code == 302
    fighter3.refresh_from_db()
    assert fighter3.level == 2


@pytest.mark.story("U350")
def test_scoping(club, login, other_player, foreign_member, fighter3):
    assert login(foreign_member).get(url(club, fighter3)).status_code == 404
    assert login(other_player).get(url(club, fighter3)).status_code == 403
    assert post(login(other_player), club, fighter3, level_first=2).status_code == 403


@pytest.mark.story("U350")
def test_character_without_a_class_gets_a_notice(club, login, player, character):
    page = login(player).get(url(club, character)).content.decode()
    assert "Set a class and a level first" in page


@pytest.mark.story("U358")
def test_header_shows_every_class(club, login, player, multi):
    page = login(player).get(detail(club, multi)).content.decode()
    assert "Fighter 3 / Wizard 2" in page
    assert "Classes and level history" in page


@pytest.mark.story("U358")
def test_header_is_unchanged_for_a_single_class(club, login, player, fighter3):
    page = login(player).get(detail(club, fighter3)).content.decode()
    assert "&middot; Fighter" in page
    assert "Fighter 3" not in page


@pytest.mark.story("U358")
def test_custom_badge_stays(club, login, player, character):
    character.char_class = "Ranger"
    character.level = 2
    character.save()
    page = login(player).get(detail(club, character)).content.decode()
    assert "Ranger" in page
    assert "waiting for admin review" in page


@pytest.mark.browser
@pytest.mark.story("U360")
def test_phone_page_has_no_sideways_scroll_and_keyboard_reaches_save(transactional_db, live_server):
    call_command("seed_demo", verbosity=0)
    character = Character.objects.get(club__slug="demo", name="Aria Windrunner")
    client = Client()
    client.force_login(character.owner.user)
    session_id = client.cookies["sessionid"].value
    page_url = live_server.url + reverse("characters:classes", args=["demo", character.pk])

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 390, "height": 844})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(page_url)
            page.wait_for_load_state("networkidle")
            assert page.evaluate("document.documentElement.scrollWidth") <= 390
            page.locator("#id_level_first").focus()
            reached = set()
            for _ in range(8):
                page.keyboard.press("Tab")
                reached.add(page.evaluate("document.activeElement.tagName"))
                if page.evaluate("document.activeElement.type") == "submit":
                    break
            assert page.evaluate("document.activeElement.type") == "submit"
        finally:
            browser.close()
