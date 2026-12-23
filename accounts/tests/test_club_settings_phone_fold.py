"""Club settings fold its form cards on a phone (U904)."""

import pytest
from bs4 import BeautifulSoup
from django.core.management import call_command
from django.urls import reverse

from accounts.features import set_feature
from accounts.tests.test_club_settings_one_save import _post_data
from tests.browser import open_page, session_cookie

pytestmark = pytest.mark.story("U904")

FOLD_IDS = ["features", "rules-edition", "starting-level", "ability-scores", "hit-points", "pets"]
BAD = {
    "starting_level": 99,
    "point_buy_budget": 9999,
    "timezone": "Not/AZone",
    "hit_point_method": "bogus",
    "pet_sale_percent": 999,
}


def _url(club):
    return reverse("accounts:club_settings", args=[club.slug])


def _soup(response):
    return BeautifulSoup(response.content.decode(), "html.parser")


@pytest.mark.django_db
def test_get_has_eight_folds_in_the_form(club, club_admin_client):
    set_feature(club, "pets", True)
    soup = _soup(club_admin_client.get(_url(club)))
    folds = soup.select("[data-wm-phone-fold]")
    form = soup.select_one("#club-settings-form")
    assert len(folds) == 8
    for fold in folds:
        assert form in fold.parents
        assert "wm-card" in fold["class"]
        header = fold.find(recursive=False)
        assert "wm-card-header" in header["class"]
        assert header.find("h2").find(["a", "button"]) is None


@pytest.mark.django_db
def test_ids_sit_on_folds_and_save_bar_stays_outside(club, club_admin_client):
    set_feature(club, "pets", True)
    soup = _soup(club_admin_client.get(_url(club)))
    for name in FOLD_IDS:
        assert soup.select_one(f"#{name}").has_attr("data-wm-phone-fold"), name
    assert soup.select_one("#email").find_parent(attrs={"data-wm-phone-fold": True}) is None
    save_bar = soup.select_one(".wm-save-bar")
    assert save_bar.find_parent(attrs={"data-wm-phone-fold": True}) is None
    assert soup.select_one("#club-settings-form") in save_bar.parents


@pytest.mark.django_db
def test_errors_sit_inside_the_folds_that_own_them(club, club_admin_client):
    set_feature(club, "pets", True)
    data = _post_data(club, **BAD)
    soup = _soup(club_admin_client.post(_url(club), data))
    flagged = 0
    for fold in soup.select("[data-wm-phone-fold]"):
        if fold.select(".is-invalid, .errorlist"):
            flagged += 1
    assert flagged >= 4
    for name in ("features", "rules-edition"):
        fold = soup.select_one(f"#{name}")
        assert not fold.select(".is-invalid, .errorlist"), name


@pytest.mark.browser
def test_phone_folds_are_closed_short_and_save(transactional_db, live_server):
    from playwright.sync_api import sync_playwright

    session = _demo_session()
    with sync_playwright() as pw:
        browser, page = _demo_page_with(pw, live_server, session, 320, 568)
        try:
            assert page.evaluate("document.documentElement.scrollHeight") <= 4544
            for toggle in page.locator("[data-wm-phone-fold-toggle]").all():
                assert toggle.bounding_box()["height"] >= 44
            assert page.locator("[data-wm-phone-fold] .wm-card-body:visible").count() == 0
            page.get_by_role("button", name="Save", exact=True).click()
            page.wait_for_selector("text=Club settings saved.")
        finally:
            browser.close()


@pytest.mark.browser
def test_phone_bad_value_in_closed_fold_opens_it(transactional_db, live_server):
    from playwright.sync_api import sync_playwright

    session = _demo_session()
    with sync_playwright() as pw:
        browser, page = _demo_page_with(pw, live_server, session, 320, 568)
        try:
            toggle = page.locator("[data-wm-phone-fold-toggle]", has_text="Starting level")
            toggle.click()
            page.fill('input[name="starting_level"]', "99")
            toggle.click()
            page.get_by_role("button", name="Save", exact=True).click()
            assert toggle.get_attribute("aria-expanded") == "true"
            assert page.evaluate("document.activeElement.name") == "starting_level"
        finally:
            browser.close()


@pytest.mark.browser
def test_desktop_has_no_fold_toggle(transactional_db, live_server):
    from playwright.sync_api import sync_playwright

    session = _demo_session()
    with sync_playwright() as pw:
        browser, page = _demo_page_with(pw, live_server, session, 1280, 800)
        try:
            assert page.locator("[data-wm-phone-fold-toggle]").count() == 0
            assert page.locator("[data-wm-phone-fold] .wm-card-body:visible").count() == 8
        finally:
            browser.close()


def _demo_session():
    from accounts.models import User

    call_command("seed_demo", verbosity=0)
    return session_cookie(User.objects.get(email="gm@example.com"))


def _demo_page_with(pw, live_server, session, width, height):
    return open_page(
        pw, live_server, session, "/c/demo/accounts/settings/", width=width, height=height
    )
