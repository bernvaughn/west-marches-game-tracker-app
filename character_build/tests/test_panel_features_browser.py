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
            if width < 768:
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
            assert first.bounding_box()["height"] <= 64
        finally:
            browser.close()


@pytest.mark.browser
@pytest.mark.story("U1651")
def test_long_name_with_uses_and_picks_stays_readable(
    transactional_db, live_server, club, character, player
):
    from playwright.sync_api import sync_playwright

    fighter = CharacterClass.objects.create(club=club, name="Fighter")
    OptionFeature.objects.create(
        club=club,
        character_class=fighter,
        name="A Very Long Feature Name That Goes On And On Forever",
        level=3,
        uses_kind="fixed",
        uses_count=3,
        recharge="long",
    )
    OptionFeature.objects.create(
        club=club,
        character_class=fighter,
        name="Skill Training With A Long Name Too",
        level=1,
        choice_kind="skill",
        choice_count=2,
    )
    character.class_option = fighter
    character.level = 5
    character.save()
    session = session_cookie(player)
    path = reverse("characters:detail", args=[club.slug, character.pk]) + "?tab=features"
    with sync_playwright() as pw:
        browser, page = open_page(pw, live_server, session, path, width=390)
        try:
            widths = page.eval_on_selector_all(
                ".wm-build-name", "els => els.map(e => e.getBoundingClientRect().width)"
            )
            assert widths and min(widths) >= 100
            inside = page.eval_on_selector_all(
                ".wm-build-trail",
                """els => els.map(e => {
                  const t = e.getBoundingClientRect();
                  const s = e.closest('summary').getBoundingClientRect();
                  return t.left >= s.left - 1 && t.right <= s.right + 1;
                })""",
            )
            assert all(inside)
            apart = page.eval_on_selector_all(
                ".wm-build-summary",
                """els => els.map(e => {
                  const b = e.querySelector('.wm-level-badge').getBoundingClientRect();
                  const t = e.querySelector('.wm-build-trail');
                  const r = t.getBoundingClientRect();
                  const overlapsBadge = r.top < b.bottom && r.bottom > b.top && r.left < b.right;
                  return !overlapsBadge && t.scrollWidth <= t.clientWidth + 1;
                })""",
            )
            assert all(apart)
        finally:
            browser.close()


@pytest.mark.browser
@pytest.mark.story("U1652")
def test_filters_and_desktop_pane(transactional_db, live_server, club, character, player):
    from playwright.sync_api import sync_playwright

    fighter = CharacterClass.objects.create(club=club, name="Fighter")
    species = Species.objects.create(club=club, name="Dragonborn")
    OptionFeature.objects.create(
        club=club,
        character_class=fighter,
        name="Second Wind",
        level=1,
        uses_kind="fixed",
        uses_count=2,
        recharge="short",
        description="Heal yourself.",
    )
    OptionFeature.objects.create(
        club=club, character_class=fighter, name="Extra Attack", level=5, description="Hit twice."
    )
    OptionFeature.objects.create(
        club=club, species=species, name="Draconic Ancestry", level=1, description="Dragon kin."
    )
    character.class_option = fighter
    character.species_option = species
    character.level = 5
    character.save()
    session = session_cookie(player)
    path = reverse("characters:detail", args=[club.slug, character.pk]) + "?tab=features"
    with sync_playwright() as pw:
        browser, page = open_page(pw, live_server, session, path, width=1280)
        try:
            chips = page.locator("[data-wm-filter]")
            labels = [t.strip() for t in chips.all_inner_texts()]
            assert labels == ["All", "Has uses", "Class", "Species"]
            assert min(b["height"] for b in [c.bounding_box() for c in chips.all()]) >= 44
            list_box = page.locator("#sheet-feature-list").bounding_box()
            pane = page.locator(".wm-feature-pane")
            assert pane.bounding_box()["x"] > list_box["x"] + list_box["width"] - 1
            assert pane.locator(".wm-feature-pane-title").inner_text() == "Second Wind"
            page.locator(".wm-build-feature", has_text="Extra Attack").locator("summary").click()
            assert pane.locator(".wm-feature-pane-title").inner_text() == "Extra Attack"
            assert "Hit twice." in pane.inner_text()
            page.locator("[data-wm-filter=species]").click()
            assert page.locator(".wm-build-feature:visible").count() == 1
            assert pane.locator(".wm-feature-pane-title").inner_text() == "Draconic Ancestry"
            assert page.locator("[data-wm-group-count]:visible").all_inner_texts() == ["(1)"]
            page.emulate_media(media="print")
            assert page.locator(".wm-build-feature:visible").count() == 3
            assert not pane.is_visible()
            assert not page.locator(".wm-filter-chips").is_visible()
        finally:
            browser.close()
