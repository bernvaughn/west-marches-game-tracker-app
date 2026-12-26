"""The Spells tab on a phone and on a desktop."""

import pytest
from django.urls import reverse

from accounts.models import Membership
from spells.models import CharacterSpell
from spells.tests import factories

pytestmark = [pytest.mark.browser, pytest.mark.django_db, pytest.mark.story("U1556")]


@pytest.fixture
def caster_url(live_server, club, player):
    club_x = club
    owner = Membership.objects.get(user=player, club=club)
    wizard = factories.wizard_class(club_x)
    character = factories.caster(club_x, owner, [(wizard, 5)], intelligence=18)
    key = f"class-{wizard.pk}"
    for spell, name in (
        (factories.fire_bolt(club_x), "cantrip"),
        (factories.fireball(club_x), "spell"),
    ):
        CharacterSpell.objects.create(character=character, spell=spell, source_key=key, list=name)
    return live_server.url + reverse("characters:detail", args=[club_x.slug, character.pk])


def _open(live_server, login, player, url, width):
    from playwright.sync_api import sync_playwright

    session_id = login(player).cookies["sessionid"].value
    pw = sync_playwright().start()
    browser = pw.chromium.launch()
    page = browser.new_page(viewport={"width": width, "height": 800})
    page.context.add_cookies([{"name": "sessionid", "value": session_id, "url": url}])
    page.route("**/todo-badges/**", lambda route: route.abort())
    page.goto(url)
    page.wait_for_load_state("networkidle")
    page.click("#sheet-tab-spells")
    return pw, browser, page


def test_phone_rows_are_short_and_open_by_keyboard(live_server, login, player, caster_url):
    pw, browser, page = _open(live_server, login, player, caster_url, 390)
    try:
        box = page.locator(".wm-spell-slots").bounding_box()
        assert box["y"] + box["height"] <= 800
        row = page.locator(".wm-sheet-spell-summary").first
        line = page.evaluate("() => parseFloat(getComputedStyle(document.body).lineHeight)")
        assert row.bounding_box()["height"] <= 3 * line + 16
        row.focus()
        page.keyboard.press("Enter")
        assert page.locator("details.wm-sheet-spell[open] .wm-spell-text").first.is_visible()
    finally:
        browser.close()
        pw.stop()


def test_desktop_has_two_columns_beside_the_strip(live_server, login, player, caster_url):
    pw, browser, page = _open(live_server, login, player, caster_url, 1280)
    try:
        strip = page.locator(".wm-spell-strip").bounding_box()
        groups = page.locator(".wm-spell-groups").bounding_box()
        assert groups["x"] >= strip["x"] + strip["width"] - 1
        columns = page.evaluate(
            "() => getComputedStyle(document.querySelector('.wm-sheet-spell-list'))"
            ".gridTemplateColumns.split(' ').length"
        )
        assert columns == 2
    finally:
        browser.close()
        pw.stop()


@pytest.fixture
def filter_url(live_server, club, player):
    from spells.models import Spell

    owner = Membership.objects.get(user=player, club=club)
    wizard = factories.wizard_class(club)
    character = factories.caster(club, owner, [(wizard, 5)], intelligence=18)
    key = f"class-{wizard.pk}"
    specs = [
        (0, {}),
        (1, {}),
        (1, {"concentration": True}),
        (2, {"ritual": True}),
        (3, {}),
        (3, {}),
    ]
    for i, (level, extra) in enumerate(specs):
        spell = Spell.objects.create(club=club, name=f"Filter {i}", level=level, **extra)
        CharacterSpell.objects.create(
            character=character,
            spell=spell,
            source_key=key,
            list="cantrip" if level == 0 else "spell",
        )
    return live_server.url + reverse("characters:detail", args=[club.slug, character.pk])


@pytest.mark.story("U1558")
def test_chips_filter_by_keyboard_and_print_shows_all(live_server, login, player, filter_url):
    pw, browser, page = _open(live_server, login, player, filter_url, 390)
    try:
        group = page.get_by_role("group", name="Filter spells")
        chip = group.get_by_role("button", name="Concentration")
        assert chip.bounding_box()["height"] >= 44 - 1
        chip.focus()
        page.keyboard.press("Space")
        assert chip.get_attribute("aria-pressed") == "true"
        assert group.get_by_role("button", name="All").get_attribute("aria-pressed") == "false"
        visible = page.locator(".wm-sheet-spell-item:visible")
        assert visible.count() == 1
        assert page.locator("[data-spell-none]").is_hidden()
        assert page.locator("[data-spell-group]:visible").count() == 1
        page.emulate_media(media="print")
        shown = page.evaluate(
            "() => [...document.querySelectorAll('.wm-sheet-spell-item')]"
            ".filter(e => getComputedStyle(e).display !== 'none').length"
        )
        assert shown == 6
        page.emulate_media(media="screen")
        group.get_by_role("button", name="All").click()
        assert page.locator(".wm-sheet-spell-item:visible").count() == 6
    finally:
        browser.close()
        pw.stop()
