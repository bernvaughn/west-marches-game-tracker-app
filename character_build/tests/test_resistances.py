"""Damage resistances on the character sheet and in get_character."""

import pytest
from bs4 import BeautifulSoup
from django.urls import reverse
from playwright.sync_api import sync_playwright

from character_build.build import pending_parts
from character_build.models import CharacterChoice
from character_options.models import FeatureOption, OptionFeature, Species

pytestmark = pytest.mark.story("U818")


def resistance(key, **fields):
    return {"target": "resistance", "key": key, "amount": "resistance", **fields}


@pytest.fixture
def hero(character, club):
    character.species_option = Species.objects.create(club=club, name="Tiefling")
    character.level = 1
    character.save()
    return character


def grant(hero, name, *effects, **fields):
    return OptionFeature.objects.create(
        club=hero.club, species=hero.species_option, name=name, effects=list(effects), **fields
    )


def sheet_url(hero):
    return reverse("characters:detail", args=[hero.club.slug, hero.pk])


def sheet_resistances(client, hero):
    response = client.get(sheet_url(hero))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    return [
        [part.get_text(strip=True) for part in row.find_all("span")]
        for row in soup.select(".wm-build-skills .wm-build-resistance-list li")
    ]


@pytest.mark.django_db
def test_sheet_lists_resistances_and_updates_after_option_changes(hero, login, player):
    client = login(player)
    grant(hero, "Ash Skin", resistance("cold", id="e1"), resistance("cold", id="e2"))
    legacy = grant(hero, "Fiendish Legacy", choice_kind="option", choice_count=1)
    infernal = FeatureOption.objects.create(
        feature=legacy, name="Infernal", effects=[resistance("fire", id="e1")]
    )
    chthonic = FeatureOption.objects.create(
        feature=legacy, name="Chthonic", effects=[resistance("necrotic", id="e1")]
    )
    pick = CharacterChoice.objects.create(character=hero, feature=legacy, option=infernal)

    assert sheet_resistances(client, hero) == [
        ["Cold", "Ash Skin"],
        ["Fire", "Fiendish Legacy: Infernal"],
    ]

    pick.option = chthonic
    pick.save(update_fields=["option"])
    assert sheet_resistances(client, hero) == [
        ["Cold", "Ash Skin"],
        ["Necrotic", "Fiendish Legacy: Chthonic"],
    ]


@pytest.mark.django_db
def test_resistance_choice_is_pending_until_valid_parts_are_set(hero, login, player):
    ward = grant(
        hero,
        "Pick Ward",
        resistance("choice", id="e1", choose={"count": 2, "from": ["cold", "acid"]}),
    )
    client = login(player)
    assert [(part.feature, part.effect_ids) for part in pending_parts(hero)] == [(ward, ("e1",))]
    assert sheet_resistances(client, hero) == []

    pick = CharacterChoice.objects.create(character=hero, feature=ward, parts={"e1": ["cold"]})
    assert pending_parts(hero)
    assert sheet_resistances(client, hero) == []

    pick.parts = {"e1": ["cold", "acid"]}
    pick.save(update_fields=["parts"])
    assert pending_parts(hero) == []
    assert sheet_resistances(client, hero) == [["Acid", "Pick Ward"], ["Cold", "Pick Ward"]]


@pytest.mark.django_db
def test_get_character_returns_resistances_with_sources(hero, mcp, gm_connection):
    grant(hero, "Ash Skin", resistance("cold", id="e1"), sort_order=1)
    legacy = grant(hero, "Winter Legacy", choice_kind="option", choice_count=1, sort_order=2)
    option = FeatureOption.objects.create(
        feature=legacy, name="Frost", effects=[resistance("cold", id="e1")]
    )
    CharacterChoice.objects.create(character=hero, feature=legacy, option=option)

    status, result = mcp(gm_connection[1], "get_character", character_id=hero.pk)
    assert status == 200 and not result.get("isError"), result
    assert result["structuredContent"]["build"]["resistances"] == [
        {"key": "cold", "label": "Cold", "sources": ["Ash Skin", "Winter Legacy: Frost"]}
    ]


@pytest.mark.browser
def test_resistance_sources_fit_sheet_at_mobile_and_desktop_widths(
    hero, login, player, live_server
):
    grant(
        hero,
        "Ancient Ward of the Forgotten Citadel Beyond the Frozen Mountains",
        resistance("cold", id="e1"),
        resistance("fire", id="e2"),
    )
    session_id = login(player).cookies["sessionid"].value

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        page.context.add_cookies(
            [{"name": "sessionid", "value": session_id, "url": live_server.url}]
        )
        response = page.goto(live_server.url + sheet_url(hero) + "?tab=abilities")
        assert response is not None and response.ok
        sources = page.locator(".wm-build-resistance-list .wm-build-src")
        assert sources.count() == 2
        for width in (390, 1280):
            page.set_viewport_size({"width": width, "height": 844})
            assert sources.evaluate_all(
                """sources => sources.every(source => {
                    const box = source.getBoundingClientRect();
                    return box.left >= 0 && box.right <= innerWidth
                        && source.scrollWidth <= source.clientWidth;
                })"""
            )
        browser.close()
