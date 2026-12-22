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
@pytest.mark.story("U865")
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
            assert page.eval_on_selector_all(".wm-build-feature-head", CLIPPED) == []
            assert page.eval_on_selector_all(".wm-build-feature-head", OVERLAPS) == []
            assert page.locator(".wm-build-group-title").count() == 0
            page.locator(".wm-build-desc summary").first.click()
            assert page.locator(".wm-build-desc[open]").count() == 1
        finally:
            browser.close()
