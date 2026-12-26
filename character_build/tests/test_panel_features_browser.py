"""Browser checks for the Features tab at 390 and 1280 wide. Run with ``-m browser``."""

import pytest
from django.urls import reverse

from character_options.models import (
    Background,
    CharacterClass,
    OptionFeature,
    Species,
)
from tests.browser import open_page, session_cookie

CLIPPED = """els => els.filter(e => e.scrollWidth > e.clientWidth + 1
  || e.getBoundingClientRect().right > window.innerWidth + 1).map(e => e.textContent.trim())"""

OVERLAPS = """els => {
  const boxes = els.map(e => e.getBoundingClientRect());
  return boxes.slice(1).map((b, i) => b.top < boxes[i].bottom - 1).filter(Boolean);
}"""


@pytest.mark.browser
@pytest.mark.story("U1651")
@pytest.mark.parametrize("width", [390, 1280])
def test_features_tab_is_not_clipped(transactional_db, live_server, club, character, player, width):
    from playwright.sync_api import sync_playwright

    fighter = CharacterClass.objects.create(club=club, name="Fighter")
    species = Species.objects.create(club=club, name="Dragonborn")
    bg = Background.objects.create(club=club, name="Criminal")
    long_name = "An Extraordinarily Long Feature Name That Must Wrap Inside The Narrow Screen"
    OptionFeature.objects.create(
        club=club,
        character_class=fighter,
        name=long_name,
        level=5,
        description="Details.",
    )
    OptionFeature.objects.create(
        club=club,
        character_class=fighter,
        name="Skill Training",
        level=1,
        choice_kind="skill",
        choice_count=1,
    )
    OptionFeature.objects.create(club=club, species=species, name="Draconic Ancestry", level=1)
    OptionFeature.objects.create(club=club, background=bg, name="Criminal Contact", level=1)
    character.class_option = fighter
    character.species_option = species
    character.background_option = bg
    character.level = 5
    character.save()
    session = session_cookie(player)
    path = reverse("characters:detail", args=[club.slug, character.pk]) + "?tab=features"
    with sync_playwright() as pw:
        browser, page = open_page(pw, live_server, session, path, width=width)
        try:
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            assert page.eval_on_selector_all(".wm-build-summary", CLIPPED) == []
            assert page.eval_on_selector_all(".wm-build-summary", OVERLAPS) == []
            assert page.locator(".wm-build-group-title").count() >= 1
            summary = page.locator(".wm-build-summary").first
            assert summary.bounding_box()["height"] >= 44
            summary.focus()
            page.keyboard.press("Enter")
            assert page.locator(".wm-build-row[open]").count() == 1
            page.keyboard.press("Space")
            assert page.locator(".wm-build-row[open]").count() == 0
        finally:
            browser.close()


@pytest.mark.browser
@pytest.mark.story("U1651")
def test_fighter_table_group_first_with_pips_and_two_line_rows(
    transactional_db, live_server, club, character, player
):
    from playwright.sync_api import sync_playwright

    fighter = CharacterClass.objects.create(club=club, name="Fighter")
    for name, level, count in (("Second Wind", 1, 2), ("Action Surge", 2, 1)):
        OptionFeature.objects.create(
            club=club,
            character_class=fighter,
            name=name,
            level=level,
            uses_kind="fixed",
            uses_count=count,
            recharge="short",
            description="Long text. " * 40,
        )
    character.class_option = fighter
    character.level = 5
    character.save()
    session = session_cookie(player)
    path = reverse("characters:detail", args=[club.slug, character.pk]) + "?tab=features"
    with sync_playwright() as pw:
        browser, page = open_page(pw, live_server, session, path, width=390)
        try:
            assert "Use at the table" in page.locator(".wm-build-group-title").first.inner_text()
            first = page.locator(".wm-build-feature").first
            assert first.locator(".wm-pip").count() >= 1
            assert page.locator(".wm-build-row[open]").count() == 0
            line = page.evaluate("parseFloat(getComputedStyle(document.body).lineHeight) || 24")
            assert first.bounding_box()["height"] <= line * 4
        finally:
            browser.close()
