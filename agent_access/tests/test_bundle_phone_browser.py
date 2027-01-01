"""The bundle page has no sideways scrolling on a phone."""

import pytest
from django.urls import reverse

from agent_access.change_kinds.bundle import flat_to_children, propose_bundle
from agent_access.tests.test_bundle_child_names import _flat, _targets, admin, conn  # noqa: F401

pytestmark = [pytest.mark.story("STORY"), pytest.mark.browser]

LONG = "Averyveryverylongunbrokenwordthatkeepsgoing" * 6 + " " + "text " * 200


def test_bundle_page_fits_375(
    transactional_db,
    live_server,
    conn,  # noqa: F811
    se_club,
    admin,  # noqa: F811
    client,
):
    from playwright.sync_api import sync_playwright

    t = _targets(se_club)
    flat = _flat(t)
    flat["spells"][0]["description"] = LONG
    flat["features"][0]["description"] = LONG
    change, _ = propose_bundle(conn, flat_to_children(flat))
    client.force_login(admin)
    session_id = client.cookies["sessionid"].value
    path = reverse("agent_access:bundle_detail", args=[se_club.slug, change.pk])
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            context = browser.new_context(viewport={"width": 375, "height": 800})
            context.add_cookies(
                [{"name": "sessionid", "value": session_id, "url": live_server.url}]
            )
            page = context.new_page()
            assert page.goto(live_server.url + path).ok
            page.evaluate("document.fonts.ready")
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        finally:
            browser.close()
