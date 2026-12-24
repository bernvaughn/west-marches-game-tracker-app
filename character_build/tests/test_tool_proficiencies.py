"""Feature tool grants on the character sheet."""

import pytest
from bs4 import BeautifulSoup
from django.urls import reverse
from playwright.sync_api import sync_playwright

from character_options.models import CharacterClass, OptionFeature


@pytest.fixture
def hero(character, club):
    character.class_option = CharacterClass.objects.create(club=club, name="Rogue")
    character.level = 3
    character.save()
    return character


def grant(hero, name, keys, **fields):
    return OptionFeature.objects.create(
        club=hero.club, character_class=hero.class_option, name=name, grants_tools=keys, **fields
    )


@pytest.mark.django_db
@pytest.mark.story("U783")
def test_sheet_lists_granted_tools_and_their_sources(hero, login, player):
    client = login(player)
    url = reverse("characters:detail", args=[hero.club.slug, hero.pk])
    grant(hero, "Retired training", ["forgery_kit"], is_active=False)
    grant(hero, "Advanced training", ["thieves_tools"], level=4)
    response = client.get(url)
    assert response.status_code == 200
    assert b'<h3 class="wm-sheet-subtitle">Tools</h3>' not in response.content

    grant(hero, "Field training", ["herbalism_kit", "disguise_kit", "obsolete_key"], sort_order=1)
    grant(hero, "Herbal lore", ["herbalism_kit"], sort_order=2)
    response = client.get(url)
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert soup.select_one(".wm-build-skills > h3:last-of-type").get_text(strip=True) == "Tools"
    assert [
        [part.get_text(strip=True) for part in row.find_all("span")]
        for row in soup.select(".wm-build-tool-list li")
    ] == [
        ["Disguise Kit", "Proficient", "Field training"],
        ["Herbalism Kit", "Proficient", "Field training, Herbal lore"],
    ]


@pytest.mark.browser
@pytest.mark.story("U783")
def test_tool_rows_fit_at_390_px(hero, login, player, live_server):
    grant(hero, "Gaming and instrument training", ["three_dragon_ante_set", "pan_flute"])
    session_id = login(player).cookies["sessionid"].value
    url = live_server.url + reverse("characters:detail", args=[hero.club.slug, hero.pk])

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 390, "height": 844})
        page.context.add_cookies(
            [{"name": "sessionid", "value": session_id, "url": live_server.url}]
        )
        assert page.goto(url + "?tab=abilities").ok
        rows = page.locator(".wm-build-tool-list li")
        assert rows.count() == 2
        assert rows.evaluate_all(
            """rows => rows.every(row => {
                const box = row.getBoundingClientRect();
                return box.left >= 0 && box.right <= innerWidth
                    && row.scrollWidth <= row.clientWidth;
            })"""
        )
        browser.close()
