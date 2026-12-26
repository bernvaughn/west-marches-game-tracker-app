"""Check the spell swap prompt and page on a phone and a desktop."""

import pytest
from django.urls import reverse

from spells.models import CharacterSpell
from spells.tests.test_swap_service import gm, owner, setup  # noqa: F401

pytestmark = [pytest.mark.story("U883"), pytest.mark.browser]


@pytest.mark.parametrize("width", [390, 1280])
def test_swap_from_the_notice(width, transactional_db, live_server, club, player, login, setup):  # noqa: F811
    from playwright.sync_api import expect, sync_playwright

    hero, offer, old_cantrip, _s, spark, *_rest = setup
    session_id = login(player).cookies["sessionid"].value
    path = reverse("characters:detail", args=[club.slug, hero.pk])
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            context = browser.new_context(viewport={"width": width, "height": 844})
            context.add_cookies(
                [{"name": "sessionid", "value": session_id, "url": live_server.url}]
            )
            page = context.new_page()
            assert page.goto(live_server.url + path).ok
            page.evaluate("document.fonts.ready")
            page.get_by_role("link", name="Swap a spell").first.click()
            page.wait_for_load_state()
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            page.get_by_label("Cantrip: Fire Bolt").check()
            page.get_by_label("Cantrip: Spark").check()
            page.get_by_role("button", name="Swap").first.click()
            page.wait_for_load_state()
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            expect(page.get_by_role("link", name="Swap a spell")).to_have_count(0)
        finally:
            browser.close()
    assert CharacterSpell.objects.filter(character=hero, spell=spark).exists()


@pytest.mark.story("U1556")
def test_swap_details_shows_the_text_then_swaps(
    transactional_db,
    live_server,
    club,
    player,
    login,
    setup,  # noqa: F811
):
    from playwright.sync_api import expect, sync_playwright

    hero, offer, old_cantrip, _s, spark, *_rest = setup
    spark.description = "Tiny sparks fly out."
    spark.save()
    session_id = login(player).cookies["sessionid"].value
    path = reverse("spells:swap", args=[club.slug, hero.pk, offer.pk])
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            context = browser.new_context(viewport={"width": 390, "height": 844})
            context.add_cookies(
                [{"name": "sessionid", "value": session_id, "url": live_server.url}]
            )
            page = context.new_page()
            assert page.goto(live_server.url + path).ok
            page.get_by_label("Cantrip: Fire Bolt").check()
            row = page.locator("fieldset", has_text="swap in").locator(
                "details", has_text="of Spark"
            )
            row.locator("summary").click()
            expect(row).to_contain_text("Tiny sparks fly out.")
            assert page.get_by_label("Cantrip: Fire Bolt").is_checked()
            assert not page.get_by_label("Cantrip: Spark").is_checked()
            page.get_by_label("Cantrip: Spark").check()
            page.get_by_role("button", name="Swap spell").click()
            page.wait_for_load_state()
        finally:
            browser.close()
    assert CharacterSpell.objects.filter(character=hero, spell=spark).exists()
