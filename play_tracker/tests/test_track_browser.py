"""Browser checks for tap to track at 390 and 1280 wide. Run with ``-m browser``."""

import pytest
from django.test import Client
from django.urls import reverse

from accounts.models import Membership
from play_tracker.tests import factories


@pytest.mark.browser
@pytest.mark.story("U764")
@pytest.mark.parametrize("width", [390, 1280])
def test_tap_spends_without_reload(transactional_db, live_server, club, player, width):
    from playwright.sync_api import sync_playwright

    wiz = factories.wizard(club, Membership.objects.get(user=player, club=club))
    copy = factories.make_play_copy(wiz)
    client = Client()
    client.force_login(player)
    session_id = client.cookies["sessionid"].value
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": width, "height": 800})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        path = reverse("play_tracker:play_copy", args=[club.slug, copy.pk])
        page.goto(live_server.url + path + "?tab=spells")
        page.wait_for_load_state("networkidle")
        try:
            circle = page.locator('[aria-label="1st-level slot 1 of 4, ready"]')
            box = circle.bounding_box()
            assert box["width"] >= 44 and box["height"] >= 44
            circle.click()
            spent = page.locator('[aria-label="1st-level slot 1 of 4, spent"]')
            spent.wait_for()
            assert spent.get_attribute("aria-pressed") == "true"
            assert page.url.split("#")[0].endswith(f"/copies/{copy.pk}/?tab=spells")
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        finally:
            browser.close()


def _session_id(player):
    client = Client()
    client.force_login(player)
    return client.cookies["sessionid"].value


def _open(pw, live_server, club, session_id, copy, width, query=""):
    browser = pw.chromium.launch()
    context = browser.new_context(viewport={"width": width, "height": 800})
    context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
    page = context.new_page()
    path = reverse("play_tracker:play_copy", args=[club.slug, copy.pk])
    page.goto(live_server.url + path + query)
    page.wait_for_load_state("networkidle")
    return browser, context, page


@pytest.mark.browser
@pytest.mark.story("U765")
@pytest.mark.parametrize("width", [390, 1280])
def test_tap_results_show_on_screen(transactional_db, live_server, club, player, width):
    from playwright.sync_api import sync_playwright

    wiz = factories.wizard(club, Membership.objects.get(user=player, club=club))
    copy = factories.make_play_copy(wiz)
    session_id = _session_id(player)
    with sync_playwright() as pw:
        browser, context, page = _open(pw, live_server, club, session_id, copy, width)
        try:
            live = page.locator("[data-pc-live]")
            page.get_by_role("button", name="Undo").click()
            live.filter(has_text="Nothing to undo.").wait_for()
            assert live.is_visible()
            assert "Nothing to undo." in live.inner_text()
            page.get_by_role("tab", name="Spells").click()
            context.set_offline(True)
            page.locator('[aria-label="1st-level slot 1 of 4, ready"]').click()
            live.filter(has_text="did not save").wait_for()
            assert "That change did not save. Check your connection." in live.inner_text()
            assert page.locator('[aria-label="1st-level slot 1 of 4, ready"]').count() == 1
        finally:
            browser.close()


@pytest.mark.browser
@pytest.mark.story("U764")
@pytest.mark.parametrize("width", [390, 1280])
def test_play_copy_layout_is_even(transactional_db, live_server, club, player, width):
    from playwright.sync_api import sync_playwright

    wiz = factories.wizard(club, Membership.objects.get(user=player, club=club))
    copy = factories.make_play_copy(wiz)
    session_id = _session_id(player)
    with sync_playwright() as pw:
        browser, context, page = _open(pw, live_server, club, session_id, copy, width)
        try:
            for name in ("Damage", "Heal"):
                box = page.get_by_role("button", name=name).bounding_box()
                assert box["height"] >= 44
            rects = page.eval_on_selector_all(
                ".wm-play-copy [data-wm-tabpanel]:not([hidden]) > section",
                "els => els.map(e => { const r = e.getBoundingClientRect();"
                " return [r.top, r.bottom]; })",
            )
            gaps = {round(b[0] - a[1]) for a, b in zip(rects, rects[1:], strict=False)}
            assert len(gaps) == 1 and gaps.pop() > 0
            left = page.eval_on_selector(".wm-play-copy", "e => e.getBoundingClientRect().left")
            head = page.eval_on_selector(".wm-page-header", "e => e.getBoundingClientRect().left")
            assert abs(left - head) < 1
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        finally:
            browser.close()


@pytest.mark.browser
@pytest.mark.story("U794")
@pytest.mark.parametrize("width", [390, 1280])
def test_restore_by_spending_shows_and_hides(transactional_db, live_server, club, player, width):
    from playwright.sync_api import sync_playwright

    from character_options.models import OptionFeature

    wiz = factories.wizard(club, Membership.objects.get(user=player, club=club))
    OptionFeature.objects.create(
        club=club,
        character_class=wiz.class_option,
        name="Illusory Self",
        level=1,
        edition=wiz.rules_edition,
        uses_kind="fixed",
        uses_count=1,
        recharge="long",
        restore_with={"kind": "spell_slot", "min_level": 2},
    )
    copy = factories.make_play_copy(wiz)
    session_id = _session_id(player)
    with sync_playwright() as pw:
        browser, context, page = _open(pw, live_server, club, session_id, copy, width)
        try:
            control = page.locator("[data-pc-trade]")
            assert not control.is_visible()
            page.locator('[aria-label="Illusory Self use 1 of 1, ready"]').click()
            page.locator('[aria-label="Illusory Self use 1 of 1, spent"]').wait_for()
            assert control.is_visible()
            control.get_by_role("button", name="Restore").click()
            page.locator('[aria-label="Illusory Self use 1 of 1, ready"]').wait_for()
            assert not control.is_visible()
            page.locator('[aria-label="2nd-level slot 1 of 3, spent"]').wait_for(state="attached")
        finally:
            browser.close()


@pytest.mark.browser
@pytest.mark.story("U766")
def test_rests_update_in_place(transactional_db, live_server, club, player):
    from playwright.sync_api import sync_playwright

    wiz = factories.wizard(club, Membership.objects.get(user=player, club=club))
    copy = factories.make_play_copy(wiz)
    copy.state = {**copy.state, "hp": 10}
    copy.save(update_fields=["state"])
    session_id = _session_id(player)
    with sync_playwright() as pw:
        browser, context, page = _open(pw, live_server, club, session_id, copy, 375)
        try:
            url = page.url
            page.locator("#pc-rests-heading").scroll_into_view_if_needed()
            page.evaluate("window.__pcMark = 1")
            for label, confirm in (
                ("Short rest", "Take a short rest"),
                ("Long rest", "Take a long rest"),
            ):
                before = page.evaluate("window.scrollY")
                page.get_by_role("button", name=label).or_(
                    page.get_by_role("link", name=label)
                ).first.click()
                modal = page.locator(".modal.show")
                modal.get_by_role("button", name=confirm).click()
                page.locator(".modal.show").wait_for(state="detached")
                page.locator("[data-pc-live]").filter(has_text=label).wait_for()
                assert page.evaluate("window.__pcMark") == 1
                assert page.url == url
                assert abs(page.evaluate("window.scrollY") - before) <= 4
            page.get_by_role("button", name="Undo").click()
            live = page.locator("[data-pc-live]")
            live.filter(has_text="Undone: Long rest").wait_for()
            assert page.locator(".wm-messages .wm-alert", has_text="Long rest").count() == 0
        finally:
            browser.close()
