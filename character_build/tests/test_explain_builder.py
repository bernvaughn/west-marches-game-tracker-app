"""The explain control on builder panels (U987)."""

import re

import pytest
from django.urls import reverse

from character_options.models import CharacterClass
from character_options.services import seed_default_options
from character_options.srd_seed import seed_srd_features

pytestmark = [pytest.mark.django_db, pytest.mark.story("U987")]

KEY = re.compile(r'id="wm-explain-([a-z_]+)-')


@pytest.fixture
def hero(club, character):
    character.class_option = CharacterClass.objects.create(club=club, name="Fighter")
    character.level = 3
    character.strength = 18
    character.max_hp = 20
    character.armor_class = 15
    character.save()
    return character


def keys(response):
    return set(KEY.findall(response.content.decode()))


def test_abilities_tab_has_controls_on_each_group(club, hero, player, login):
    character = hero
    url = reverse("characters:detail", args=[club.slug, character.pk]) + "?tab=abilities"
    response = login(player).get(url)
    body = response.content.decode()
    assert {"ability_score", "ac", "hp", "initiative", "passive_perception", "speed"} <= keys(
        response
    )
    assert body.count('aria-label="What is Initiative?"') == 1


def test_a_label_with_a_control_holds_no_abbr(club, hero, player, login):
    character = hero
    url = reverse("characters:detail", args=[club.slug, character.pk]) + "?tab=abilities"
    body = login(player).get(url).content.decode()
    for heading in re.findall(r"<h[234][^>]*>.*?</h[234]>", body, re.S):
        if "data-wm-explain" in heading:
            assert "<abbr" not in heading


def test_preview_page_has_seven_controls(club, club_admin, login):
    seed_default_options(club)
    seed_srd_features(club, editions=("2024",))
    fighter = CharacterClass.objects.get(club=club, name="Fighter")
    url = reverse("character_build:preview", args=[club.slug])
    response = login(club_admin).get(url, {"class": [f"{fighter.pk}:3"]})
    assert {
        "ability_score",
        "ability_modifier",
        "ac",
        "hp",
        "saving_throw",
        "skill",
        "proficiency_bonus",
    } <= keys(response)


def test_abilities_page_has_a_control(club, character, player, login):
    url = reverse("character_build:abilities", args=[club.slug, character.pk])
    assert "ability_score" in keys(login(player).get(url))


def test_adjust_modal_has_no_control(club, hero, club_admin, login):
    url = reverse("character_build:number_adjust", args=[club.slug, hero.pk, "ac"])
    response = login(club_admin).get(url, HTTP_HX_REQUEST="true")
    assert response.status_code == 200
    assert not keys(response)


@pytest.mark.browser
@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_controls_keep_the_layout_at_390(transactional_db, live_server, club, hero, player, scheme):
    from playwright.sync_api import sync_playwright

    from tests.browser import session_cookie

    session = session_cookie(player)
    url = reverse("characters:detail", args=[club.slug, hero.pk]) + "?tab=abilities"
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            context = browser.new_context(
                viewport={"width": 390, "height": 844}, color_scheme=scheme, has_touch=True
            )
            context.add_cookies([{"name": "sessionid", "value": session, "url": live_server.url}])
            page = context.new_page()
            page.goto(live_server.url + url)
            page.wait_for_load_state("networkidle")
            box = page.locator(".wm-sheet-numbers")
            before = box.bounding_box()["height"]
            buttons = page.locator(".wm-sheet-numbers [data-wm-explain]")
            assert buttons.count() >= 5
            for i in range(buttons.count()):
                button = buttons.nth(i)
                button.scroll_into_view_if_needed()
                button.click()
                bubble = page.locator("[role=note]:visible").first
                rect = bubble.bounding_box()
                assert rect["x"] >= 0 and rect["x"] + rect["width"] <= 390
                assert box.bounding_box()["height"] == before
                page.keyboard.press("Escape")
            assert page.evaluate("document.documentElement.scrollWidth") <= 390
        finally:
            browser.close()
