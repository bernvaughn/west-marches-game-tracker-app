"""Layout and interaction checks for the enchantment editor."""

import pytest
from django.urls import reverse

from items.models import Enchantment, ItemTag
from items.tags import SRD_TAG_NAMES, seed_club_tags
from tests.browser import open_page, session_cookie

pytestmark = [pytest.mark.story("U1767"), pytest.mark.browser]


@pytest.fixture
def editor(live_server, club, club_admin, request):
    from playwright.sync_api import sync_playwright

    seed_club_tags(club)
    session = session_cookie(club_admin)
    url = reverse("items:enchantment_create", args=[club.slug])
    if getattr(request, "param", "create") == "edit":
        for name in ("fire", "cold", "acid"):
            ItemTag.objects.create(club=club, name=name)
        enchantment = Enchantment.objects.create(
            club=club,
            name_pattern="{base} of Fire",
            choice_label="Element",
            choices=["Fire", "Cold"],
        )
        enchantment.tags_added.add(ItemTag.objects.get(club=club, name="fire"))
        url = reverse("items:enchantment_edit", args=[club.slug, enchantment.pk])
    with sync_playwright() as pw:
        browser, page = open_page(pw, live_server, session, url, width=375, height=812)
        try:
            yield page
        finally:
            browser.close()


def _check_width(page):
    assert page.evaluate(
        "document.documentElement.scrollWidth <= document.documentElement.clientWidth"
    )


def test_phone_layout_and_desktop_fields(editor):
    page = editor
    assert page.evaluate("document.documentElement.scrollHeight") < 4000
    folds = page.locator("[data-wm-phone-fold]")
    toggles = folds.locator("[data-wm-phone-fold-toggle]")
    assert toggles.count() == 4
    for toggle in toggles.all():
        assert toggle.get_attribute("aria-expanded") == "false"
        assert toggle.bounding_box()["height"] >= 44
    summaries = folds.locator("p:visible")
    assert summaries.count() == 4
    assert summaries.evaluate_all("nodes => nodes.every(n => n.scrollWidth <= n.clientWidth)")
    assert folds.locator("input:visible, textarea:visible").count() == 0
    _check_width(page)

    for toggle in toggles.all():
        toggle.click()
        assert toggle.get_attribute("aria-expanded") == "true"
    chips = page.locator(".wm-check-list--chips label")
    assert chips.count() == 5 * len(SRD_TAG_NAMES)
    assert folds.get_by_role("searchbox").count() == 0
    assert chips.evaluate_all("""labels => labels.every(label => {
        const box = label.querySelector('input').getBoundingClientRect();
        const range = document.createRange();
        range.selectNodeContents(label.lastChild);
        const text = range.getBoundingClientRect();
        return label.offsetHeight >= 44 && box.width > 0 && text.left >= box.right
            && text.top < box.bottom && text.bottom > box.top;
    })""")
    for width in (320, 414, 375):
        page.set_viewport_size({"width": width, "height": 812})
        _check_width(page)

    page.set_viewport_size({"width": 1280, "height": 900})
    toggles.first.wait_for(state="detached")
    assert toggles.count() == 0
    assert folds.locator(".row:visible").count() == 4
    assert folds.locator("p:visible").count() == 0


def test_error_reopens_choices(editor):
    page = editor
    page.fill("#id_name_pattern", "{base} of Fire")
    toggle = page.get_by_role("button", name="Choices", exact=True)
    toggle.click()
    page.fill("#id_choices", "Fire\nCold")
    toggle.click()
    assert toggle.get_attribute("aria-expanded") == "false"
    page.get_by_role("button", name="Save", exact=True).click()
    page.locator("[data-wm-phone-fold] .errorlist").first.wait_for()
    assert toggle.get_attribute("aria-expanded") == "true"
    assert page.input_value("#id_choices") == "Fire\nCold"


@pytest.mark.parametrize("editor", ["edit"], indirect=True)
def test_edit_summaries_and_independent_filters(editor):
    page = editor
    folds = page.locator("[data-wm-phone-fold]")
    assert folds.locator('button[aria-expanded="false"]').count() == 4
    assert page.get_by_text("Element · 2 choices").is_visible()
    assert page.get_by_text("1 added, 0 removed").is_visible()
    for toggle in folds.locator("[data-wm-phone-fold-toggle]").all():
        toggle.click()
    filters = folds.get_by_role("searchbox")
    assert filters.count() == 5
    assert len({box.get_attribute("aria-label") for box in filters.all()}) == 5
    assert filters.evaluate_all("boxes => boxes.every(b => b.offsetHeight >= 44)")
    page.get_by_role("searchbox", name="Filter tags: Tags added").fill("cold")
    assert page.locator("#id_tags_added label:visible").count() == 2
    assert page.locator("#id_tags_removed label:visible").count() == 13
    _check_width(page)
