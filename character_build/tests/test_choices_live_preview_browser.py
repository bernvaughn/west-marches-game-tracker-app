"""Exercise the Choices page with a keyboard at desktop and mobile widths."""

import pytest

from character_build.models import CharacterChoice
from character_build.tests import effect_factories as factories
from character_build.tests.test_numbers import hero  # noqa: F401
from character_build.tests.test_picker_preview import HINT, _url

pytestmark = [pytest.mark.story("U781"), pytest.mark.browser]


@pytest.mark.parametrize("width", [390, 1280])
def test_live_preview_preserves_focus_and_announces_changes(
    width,
    transactional_db,
    live_server,
    club,
    hero,  # noqa: F811
    player,
    login,
):
    from playwright.sync_api import expect, sync_playwright

    factories.asi_feat(club)
    factories.tough(club)
    session_id = login(player).cookies["sessionid"].value
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            context = browser.new_context(viewport={"width": width, "height": 844})
            context.add_cookies(
                [{"name": "sessionid", "value": session_id, "url": live_server.url}]
            )
            page = context.new_page()
            page.goto(live_server.url + _url(club, hero))
            page.wait_for_function("window.htmx !== undefined")
            anchor = f"#slot-{hero.slot_feature.pk}-0"
            status = page.locator(f"{anchor}-status")
            expect(status).to_have_attribute("aria-live", "polite")
            status.evaluate("(node) => { window.originalStatus = node; }")

            feat = page.get_by_label("Feat", exact=True)
            feat.focus()
            feat.press("ArrowDown")
            expect(status).to_have_text(HINT)
            expect(feat).to_be_focused()

            first = page.get_by_label("Part 1 of 2")
            second = page.get_by_label("Part 2 of 2")
            first.focus()
            with page.expect_response(lambda response: response.request.method == "POST"):
                first.press("ArrowDown")
            expect(first).to_have_value("strength")
            expect(status).to_have_text(HINT)
            expect(first).to_be_focused()
            first.press("Tab")
            expect(second).to_be_focused()
            second.press("ArrowDown")
            expect(status).to_contain_text("Strength 18 (+4) to 20 (+5)")
            expect(page.locator(f"{anchor}-live mark").first).to_have_text("20 (+5)")
            expect(second).to_be_focused()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

            feat.focus()
            feat.press("ArrowDown")
            expect(page.locator(f"{anchor}-live mark").first).to_have_text("26")
            expect(first).to_have_count(0)
            assert status.evaluate("(node) => window.originalStatus === node")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        finally:
            browser.close()
    assert not CharacterChoice.objects.exists()
