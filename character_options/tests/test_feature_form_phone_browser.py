"""Browser checks for the folded feature editor on a phone."""

import pytest
from django.urls import reverse

from character_options.models import CharacterClass, OptionFeature
from tests.browser import new_page, session_cookie

OVERFLOW = "document.documentElement.scrollWidth > document.documentElement.clientWidth"
HEIGHT = "document.documentElement.scrollHeight"
IN_VIEW = """sel => { const r = document.querySelector(sel).getBoundingClientRect();
  return r.top >= 0 && r.bottom <= window.innerHeight; }"""


@pytest.fixture
def source(club):
    return CharacterClass.objects.create(club=club, name="Fighter")


@pytest.fixture
def feature(club, source):
    return OptionFeature.objects.create(club=club, character_class=source, name="Plain", level=1)


def create_url(club, source):
    return reverse("character_options:feature_create", args=[club.slug, "classes", source.pk])


def edit_url(club, feature):
    return reverse(
        "character_options:feature_edit",
        args=[club.slug, "classes", feature.character_class_id, feature.pk],
    )


@pytest.mark.browser
@pytest.mark.story("U2331")
def test_phone_heights_and_save_in_view(
    transactional_db, live_server, club, club_admin, source, feature
):
    from playwright.sync_api import sync_playwright

    session = session_cookie(club_admin)
    with sync_playwright() as pw:
        browser, page = new_page(pw, live_server, session, width=375, height=812)
        try:
            page.goto(live_server.url + create_url(club, source))
            assert page.evaluate(HEIGHT) < 2000
            assert page.evaluate(IN_VIEW, ".wm-save-bar .btn-primary")
            page.goto(live_server.url + edit_url(club, feature))
            assert page.evaluate(HEIGHT) < 2500
            page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight / 2)")
            assert page.evaluate(IN_VIEW, ".wm-save-bar .btn-primary")
        finally:
            browser.close()


@pytest.mark.browser
@pytest.mark.story("U2331")
@pytest.mark.parametrize("width", [320, 375])
def test_no_sideways_overflow_with_all_folds_open(
    transactional_db, live_server, club, club_admin, source, width
):
    from playwright.sync_api import sync_playwright

    session = session_cookie(club_admin)
    with sync_playwright() as pw:
        browser, page = new_page(pw, live_server, session, width=width, height=812)
        try:
            page.goto(live_server.url + create_url(club, source))
            page.evaluate("document.querySelectorAll('details').forEach(d => d.open = true)")
            assert page.evaluate(OVERFLOW) is False
        finally:
            browser.close()


@pytest.mark.browser
@pytest.mark.story("U2331")
def test_uses_fields_follow_the_kind(transactional_db, live_server, club, club_admin, source):
    from playwright.sync_api import expect, sync_playwright

    session = session_cookie(club_admin)
    with sync_playwright() as pw:
        browser, page = new_page(pw, live_server, session, width=375, height=812)
        try:
            page.goto(live_server.url + create_url(club, source))
            page.locator("#feature-uses > summary").click()
            expect(page.locator("#id_uses_count")).to_be_hidden()
            page.select_option("#id_uses_kind", "fixed")
            expect(page.locator("#id_uses_count")).to_be_visible()
            expect(page.locator("#id_uses_ability")).to_be_hidden()
        finally:
            browser.close()


@pytest.mark.browser
@pytest.mark.story("U2331")
def test_error_in_closed_fold_opens_and_shows(
    transactional_db, live_server, club, club_admin, source
):
    from playwright.sync_api import expect, sync_playwright

    session = session_cookie(club_admin)
    with sync_playwright() as pw:
        browser, page = new_page(pw, live_server, session, width=375, height=812)
        try:
            page.goto(live_server.url + create_url(club, source))
            page.fill("#id_name", "Bad")
            page.locator("#feature-uses > summary").click()
            page.select_option("#id_uses_kind", "fixed")
            page.fill("#id_uses_count", "0")
            page.locator("#feature-uses > summary").click()
            page.locator(".wm-save-bar .btn-primary").click()
            page.wait_for_load_state("load")
            assert page.locator("#feature-uses").get_attribute("open") is not None
            error = page.locator("#feature-uses .text-danger").first
            expect(error).to_be_in_viewport()
        finally:
            browser.close()
