"""Browser regression test for quest notice headings (story U46).

The notice template opened a second heading instead of closing the first
(`<{{ heading }}>` instead of `</{{ heading }}>`), so the notice body,
reward list and "Turn in" button sat inside an extra heading that screen
readers announced as a heading.

Loads the Quests board and checks each notice has one closed h2 title
holding only the quest name, and that no button or reward list lives
inside an h2. Runs at 1280px and 390px.

Login uses a server-side session cookie. The session id is read *before*
entering ``sync_playwright`` (Django raises ``SynchronousOnlyOperation``
otherwise). Counts use Playwright ``expect`` assertions, which work under
the app CSP (no unsafe-eval).

Run with: pytest -n0 -m browser quests/tests/test_notice_heading_browser.py
"""

import pytest
from django.test import Client
from playwright.sync_api import expect, sync_playwright

pytestmark = [
    pytest.mark.browser,
    pytest.mark.django_db(transaction=True),
    pytest.mark.story("U46"),
]


@pytest.fixture
def board_page(player, club, live_server, quest, character, item, give):
    """Yield the Quests board page, 1280x800, with one ready notice."""
    give(character, item, 2)
    client = Client()
    client.force_login(player)
    session_id = client.cookies["sessionid"].value
    club_slug = club.slug

    pw = sync_playwright().start()
    browser = pw.chromium.launch()
    context = browser.new_context(viewport={"width": 1280, "height": 800})
    context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
    page = context.new_page()
    page.goto(f"{live_server.url}/c/{club_slug}/quests/")
    page.wait_for_load_state("networkidle")
    yield page
    context.close()
    browser.close()
    pw.stop()


def test_notice_heading_holds_only_the_quest_name(board_page):
    """One closed h2 per notice; no button or dl inside an h2."""
    page = board_page
    notices = page.locator("article.wm-notice")
    titles = page.locator("h2.wm-notice-title")
    expect(titles).to_have_count(notices.count())
    expect(page.locator("h2 button")).to_have_count(0)
    expect(page.locator("h2 dl")).to_have_count(0)


def test_notice_heading_at_390px(player, club, live_server, quest, character, item, give):
    """Same heading shape at 390px viewport."""
    # All DB access and the session read happen before sync_playwright starts.
    give(character, item, 2)
    client = Client()
    client.force_login(player)
    session_id = client.cookies["sessionid"].value
    club_slug = club.slug

    pw = sync_playwright().start()
    browser = pw.chromium.launch()
    context = browser.new_context(viewport={"width": 390, "height": 800})
    context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
    page = context.new_page()
    page.goto(f"{live_server.url}/c/{club_slug}/quests/")
    page.wait_for_load_state("networkidle")

    try:
        notices = page.locator("article.wm-notice")
        titles = page.locator("h2.wm-notice-title")
        expect(titles).to_have_count(notices.count())
        expect(page.locator("h2 button")).to_have_count(0)
        expect(page.locator("h2 dl")).to_have_count(0)
    finally:
        context.close()
        browser.close()
        pw.stop()
