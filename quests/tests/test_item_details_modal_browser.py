"""Browser regression test for the item details modal on the Quests page.

Covers the shared modal's HTMX behaviour, which Django template tests cannot
exercise:
- Clicking an "i" icon beside an item name opens the item details inside a
  normal modal card (header + body + footer), centred on the screen.
- Closing the modal and clicking the same "i" again reopens it.
- Clicking a different "i" after closing also opens the modal.
- Works at 1280px (centred card) and 390px (full-screen sheet).

The bug: the quests board carries ``hx-swap="outerHTML"`` and each "i" link
(``items/templates/items/_item_name.html``) inherited it, so the first click
replaced ``.modal-content`` itself (card lost) and the second click found no
target (nothing opened). The fix adds ``hx-swap="innerHTML"`` to the icon. The
board also disinherits all attributes (``hx-disinherit="*"``), because an
inherited ``hx-select`` empties the pop-up too.

Login uses a server-side session cookie. The session id is read *before*
entering ``sync_playwright`` (Django raises ``SynchronousOnlyOperation``
otherwise). Waits use Playwright ``expect`` assertions, which work under the
app CSP (no unsafe-eval).

Run with: pytest -n0 -m browser quests/tests/test_item_details_modal_browser.py
"""

import pytest
from django.test import Client
from playwright.sync_api import expect, sync_playwright

pytestmark = [pytest.mark.browser, pytest.mark.django_db(transaction=True)]


@pytest.fixture
def quests_page(player, club, live_server, quest, reward_item, item):
    """Yield (page, reward_item_name, item_name) on the Quests index, 1280x800.

    All database access and the session read happen before ``sync_playwright``
    starts; the test body only uses strings and the page.
    """
    client = Client()
    client.force_login(player)
    session_id = client.cookies["sessionid"].value
    reward_item_name = reward_item.name
    item_name = item.name
    club_slug = club.slug

    pw = sync_playwright().start()
    browser = pw.chromium.launch()
    context = browser.new_context(viewport={"width": 1280, "height": 800})
    context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
    page = context.new_page()
    page.goto(f"{live_server.url}/c/{club_slug}/quests/")
    page.wait_for_load_state("networkidle")
    yield page, reward_item_name, item_name
    context.close()
    browser.close()
    pw.stop()


def _open_item_modal(page, item_name):
    """Click the "i" icon for item_name and assert a normal modal card opens."""
    page.locator(f'a.wm-item-info[aria-label="Details for {item_name}"]').click()

    # The card must survive: .modal-content stays inside .modal-dialog.
    modal_content = page.locator("#app-modal .modal-dialog > .modal-content")
    expect(modal_content).to_have_count(1)

    expect(page.locator("#app-modal .modal-header")).to_be_visible()
    expect(page.locator("#app-modal .modal-title")).to_contain_text(item_name)
    expect(page.locator("#app-modal .modal-footer [data-bs-dismiss='modal']")).to_be_visible()


def _assert_centred(page):
    """At 1280px the modal dialog is horizontally centred."""
    box = page.locator("#app-modal .modal-dialog").bounding_box()
    assert box is not None, "modal dialog has no bounding box"
    viewport_center = 1280 / 2
    dialog_center = box["x"] + box["width"] / 2
    assert abs(dialog_center - viewport_center) <= 20, (
        f"modal dialog centre {dialog_center:.0f}px not near centre {viewport_center:.0f}px"
    )


def _close_modal(page):
    """Close the modal with the Close button and wait for it to hide."""
    page.locator("#app-modal .modal-footer [data-bs-dismiss='modal']").click()
    expect(page.locator("#app-modal")).not_to_have_class("show")


def test_item_details_modal_opens_closes_and_reopens(quests_page):
    """Three clicks from the Quests board all open a normal, centred modal."""
    page, reward_item_name, item_name = quests_page

    # Icon A: reward item.
    _open_item_modal(page, reward_item_name)
    _assert_centred(page)
    _close_modal(page)

    # Icon A again: the same icon after closing.
    _open_item_modal(page, reward_item_name)
    _close_modal(page)

    # Icon B: a different item (requirement).
    _open_item_modal(page, item_name)
    _close_modal(page)


def test_item_details_modal_at_390px(player, club, live_server, quest, reward_item):
    """At 390px the modal is a full-screen sheet whose card fills the width."""
    # All DB access and the session read happen before sync_playwright starts.
    client = Client()
    client.force_login(player)
    session_id = client.cookies["sessionid"].value
    reward_item_name = reward_item.name
    club_slug = club.slug

    pw = sync_playwright().start()
    browser = pw.chromium.launch()
    context = browser.new_context(viewport={"width": 390, "height": 800})
    context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
    page = context.new_page()
    page.goto(f"{live_server.url}/c/{club_slug}/quests/")
    page.wait_for_load_state("networkidle")

    try:
        page.locator(f'a.wm-item-info[aria-label="Details for {reward_item_name}"]').click()
        modal_content = page.locator("#app-modal .modal-dialog > .modal-content")
        expect(modal_content).to_have_count(1)
        expect(page.locator("#app-modal .modal-header")).to_be_visible()
        expect(page.locator("#app-modal .modal-title")).to_contain_text(reward_item_name)

        box = page.locator("#app-modal .modal-dialog").bounding_box()
        assert box is not None, "modal dialog has no bounding box"
        assert box["width"] >= 390 - 20, (
            f"modal dialog width {box['width']:.0f}px does not fill 390px viewport"
        )

        page.locator("#app-modal .modal-footer [data-bs-dismiss='modal']").click()
        expect(page.locator("#app-modal")).not_to_have_class("show")
    finally:
        context.close()
        browser.close()
        pw.stop()
