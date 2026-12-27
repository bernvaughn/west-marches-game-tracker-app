"""Check the Choose spells cards, filters and tally in a browser."""

import pytest
from django.urls import reverse

from accounts.models import Membership
from spells.models import Spell
from spells.tests import factories

pytestmark = [pytest.mark.story("U873"), pytest.mark.browser]


@pytest.mark.story("U901")
@pytest.mark.parametrize("width", [320, 390, 1280])
def test_cards_filters_and_tally(width, transactional_db, live_server, club, player, login):
    from playwright.sync_api import expect, sync_playwright

    owner = Membership.objects.get(user=player, club=club)
    wizard = factories.wizard_class(club)
    character = factories.caster(club, owner, [(wizard, 3)], intelligence=16)
    for name, level, school in [
        ("Light", 0, "evocation"),
        ("Mage Hand", 0, "conjuration"),
        ("Shield", 1, "abjuration"),
        ("Sleep", 1, "enchantment"),
        ("Web", 2, "conjuration"),
    ]:
        Spell.objects.create(
            club=club, name=name, level=level, school=school, edition="2024"
        ).classes.add(wizard)
    path = reverse("spells:choose", args=[club.slug, character.pk])
    session_id = login(player).cookies["sessionid"].value
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            context = browser.new_context(viewport={"width": width, "height": 700})
            context.add_cookies(
                [{"name": "sessionid", "value": session_id, "url": live_server.url}]
            )
            page = context.new_page()
            assert page.goto(live_server.url + path).ok
            page.evaluate("document.fonts.ready")
            cards = page.locator("[data-spell-card]")
            assert cards.count() == 5
            page.locator("[data-spell-card]", has_text="Light").locator("label").click(
                position={"x": 5, "y": 5}
            )
            page.locator('[data-spell-card]:has-text("Light") input').is_checked()
            tally = page.locator("[data-tally-field$='-cantrip']")
            expect(tally).to_contain_text("1 of")
            expect(tally).to_contain_text("1 new")
            page.locator("[data-spell-card]", has_text="Shield").locator("summary").click()
            assert not page.locator('[data-spell-card]:has-text("Shield") input').is_checked()
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            assert page.locator(".wm-spell-tally").is_visible()
            page.evaluate("window.scrollTo(0, 0)")
            if width < 576:
                tally_box = page.locator(".wm-spell-tally").bounding_box()
                assert tally_box["height"] <= 120
                assert page.locator("button[value=preview]").bounding_box()["height"] >= 44
            box = page.locator(".wm-spell-tally").bounding_box()
            assert box["y"] + box["height"] <= 700 + 1
            page.fill("#spell-q", "sle")
            expect(page.locator("[data-spell-card]:visible")).to_have_count(1)
            page.fill("#spell-q", "")
            page.select_option("#spell-school", "conjuration")
            expect(page.locator("[data-spell-card]:visible")).to_have_count(2)
            page.select_option("#spell-level", "0")
            expect(page.locator("[data-spell-card]:visible")).to_have_count(1)
            page.select_option("#spell-school", "evocation")
            expect(page.locator("[data-spell-card]:visible")).to_have_count(1)
            assert page.locator('[data-spell-card]:has-text("Light") input').is_checked()
            page.click("[data-spell-clear]")
            expect(page.locator("[data-spell-card]:visible")).to_have_count(5)
            page.fill("#spell-q", "web")
            page.click("button[value=preview]")
            expect(page.locator("main")).to_contain_text("Light")
            page.focus('[data-spell-card]:has-text("Mage Hand") input')
            page.keyboard.press("Space")
            assert page.locator('[data-spell-card]:has-text("Mage Hand") input').is_checked()
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            clipped = page.evaluate(
                "Array.from(document.querySelectorAll('.wm-spell-tally-list, [data-tally-field]'))"
                ".filter(e => e.scrollWidth > e.clientWidth"
                " || e.scrollHeight > e.clientHeight).length"
            )
            assert clipped == 0
        finally:
            browser.close()


@pytest.mark.story("U1558")
def test_details_shows_the_text_and_keeps_the_ticks(
    transactional_db, live_server, club, player, login
):
    from playwright.sync_api import expect, sync_playwright

    owner = Membership.objects.get(user=player, club=club)
    wizard = factories.wizard_class(club)
    character = factories.caster(club, owner, [(wizard, 3)], intelligence=16)
    for name, level, desc in [
        ("Light", 0, "A glow."),
        ("Shield", 1, "A warding field blocks the blow."),
        ("Sleep", 1, "Creatures drop off."),
    ]:
        Spell.objects.create(
            club=club,
            name=name,
            level=level,
            description=desc,
            scaling_text="Grows with slot level." if name == "Shield" else "",
            edition="2024",
        ).classes.add(wizard)
    path = reverse("spells:choose", args=[club.slug, character.pk])
    session_id = login(player).cookies["sessionid"].value
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            context = browser.new_context(viewport={"width": 390, "height": 844})
            context.add_cookies(
                [{"name": "sessionid", "value": session_id, "url": live_server.url}]
            )
            page = context.new_page()
            assert page.goto(live_server.url + path).ok
            page.evaluate("document.fonts.ready")
            page.locator("[data-spell-card]", has_text="Light").locator("label").click(
                position={"x": 5, "y": 5}
            )
            page.select_option("#spell-level", "1")
            shield = page.locator("[data-spell-card]", has_text="Shield")
            shield.locator("summary").click()
            expect(shield).to_contain_text("A warding field blocks the blow.")
            expect(shield).to_contain_text("Grows with slot level.")
            assert not shield.locator("input").is_checked()
            assert page.locator("#spell-level").input_value() == "1"
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            shield.locator("label").click(position={"x": 5, "y": 5})
            assert shield.locator("input").is_checked()
            page.select_option("#spell-level", "")
            assert page.locator("[data-spell-card]", has_text="Light").locator("input").is_checked()
        finally:
            browser.close()
