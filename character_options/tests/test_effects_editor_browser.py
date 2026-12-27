"""Browser checks for the folded effect rows in the feature editor."""

import pytest
from django.urls import reverse

from character_options.models import CharacterClass, OptionFeature

CLIPPED = """els => els.filter(e => e.scrollWidth > e.clientWidth + 1
  || e.getBoundingClientRect().right > window.innerWidth + 1).map(e => e.textContent.trim())"""
OVERFLOW = "document.documentElement.scrollWidth > window.innerWidth"
ARMORS = ["light", "medium", "heavy", "shield"]


@pytest.fixture
def feature(club):
    source = CharacterClass.objects.create(club=club, name="Fighter")
    effects = [
        {
            "id": f"e{i + 1}",
            "target": "armor_training",
            "key": ARMORS[i % 4],
            "amount": "proficient",
            "value": 0,
            "condition": "always",
        }
        for i in range(7)
    ]
    return OptionFeature.objects.create(
        club=club, character_class=source, name="Training", level=1, effects=effects
    )


def edit_url(club, feature):
    return reverse(
        "character_options:feature_edit",
        args=[club.slug, "classes", feature.character_class_id, feature.pk],
    )


@pytest.mark.browser
@pytest.mark.story("U1768")
@pytest.mark.story("U1769")
@pytest.mark.parametrize("width", [320, 375, 414])
def test_saved_effects_fold_and_open(
    transactional_db, live_server, club, club_admin, login, feature, width
):
    from playwright.sync_api import expect, sync_playwright

    session_id = login(club_admin).cookies["sessionid"].value
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            context = browser.new_context(viewport={"width": width, "height": 800})
            context.add_cookies(
                [{"name": "sessionid", "value": session_id, "url": live_server.url}]
            )
            page = context.new_page()
            assert page.goto(live_server.url + edit_url(club, feature)).ok
            folds = page.locator("[data-effect-fold]:visible")
            expect(folds).to_have_count(7)
            expect(folds.first).to_contain_text("Training with Light armor")
            assert page.evaluate(OVERFLOW) is False
            edit = page.get_by_role("button", name="Edit effect 1")
            assert edit.bounding_box()["height"] >= 44
            edit.click()
            row = page.locator("[data-effect-row]").first
            shown = row.locator("[data-effect-field]:visible")
            names = [e.get_attribute("data-effect-field") for e in shown.all()]
            assert names == ["target", "key", "DELETE"]
            row.locator("select").first.select_option("skill")
            names = [e.get_attribute("data-effect-field") for e in shown.all()]
            assert {"amount", "condition"} <= set(names)
            assert "value" not in names
            row.locator('[data-effect-field="amount"] select').select_option("fixed")
            names = [e.get_attribute("data-effect-field") for e in shown.all()]
            assert "value" in names
            assert page.eval_on_selector_all("[data-effect-row] select:visible", CLIPPED) == []
            assert page.evaluate(OVERFLOW) is False
            page.get_by_role("button", name="Remove effect 2").click()
            expect(page.get_by_role("button", name="Undo removing effect 2")).to_be_visible()
            assert (
                page.locator("[data-effect-row]")
                .nth(1)
                .locator('[data-effect-field="DELETE"] input')
                .is_checked()
            )
        finally:
            browser.close()
