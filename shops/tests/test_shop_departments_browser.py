"""Browser test for the departments widget on the shop edit page (U650)."""

import pytest
from django.core.management import call_command
from django.test import Client

from accounts.models import User

pytestmark = [pytest.mark.browser, pytest.mark.story("U650")]


def _session_id(user):
    client = Client()
    client.force_login(user)
    return client.cookies["sessionid"].value


@pytest.mark.parametrize("width", [1280, 390])
def test_add_remove_and_save_departments(transactional_db, live_server, width):
    call_command("seed_demo", verbosity=0)

    from playwright.sync_api import sync_playwright

    from items.models import ItemTag
    from shops.departments import MAX_DEPARTMENTS
    from shops.models import Shop

    user = User.objects.get(email="gm@example.com")
    club = user.memberships.filter(is_club_admin=True).first().club
    shop = Shop.objects.create(club=club, name="Dept test", sell_percent=100, buy_percent=50)
    tags = [ItemTag.objects.create(club=club, name=f"dept-tag-{i}") for i in range(3)]

    session_id = _session_id(user)
    shop_pk = shop.pk

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": width, "height": 900})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(f"{live_server.url}/c/{club.slug}/shops/manage/{shop_pk}/")
            page.wait_for_load_state("networkidle")
            if width < 576:
                page.locator("#shop-details .wm-phone-fold-toggle").click()
            selects = page.locator("select[name=departments]")
            add = page.locator(".wm-dept-add")
            assert selects.count() == 1
            assert add.is_visible()
            for _ in range(MAX_DEPARTMENTS - 1):
                add.click()
            assert selects.count() == MAX_DEPARTMENTS
            assert not add.is_visible()
            # Remove down to three slots.
            while selects.count() > 3:
                page.locator(".wm-dept-remove").last.click()
            assert add.is_visible()
            selects.nth(0).select_option(str(tags[0].pk))
            selects.nth(1).select_option(str(tags[1].pk))
            selects.nth(2).select_option(str(tags[2].pk))
            page.locator(".wm-dept-move-up").nth(2).click()
            page.locator("#shop-details .wm-save-bar button[type=submit]").click()
            page.wait_for_load_state("networkidle")
        finally:
            browser.close()
    names = [d.tag.name for d in shop.ordered_departments()]
    assert names == ["dept-tag-0", "dept-tag-2", "dept-tag-1"]
