"""Browser test: the See reward button opens the reward moment."""

from datetime import date

import pytest
from playwright.sync_api import expect, sync_playwright

from ledger.services import Line
from rewards.grant import grant_request
from tests.browser import context_page, new_page, session_cookie

pytestmark = [pytest.mark.browser, pytest.mark.django_db, pytest.mark.story("U976")]


@pytest.fixture
def granted(reward_request, game_master):
    grant_request(
        reward_request,
        by=game_master,
        lines=[Line(item=reward_request.lines.first().item, quantity=2)],
        coins=500,
        xp=300,
        points=0,
        note="Rewards",
        date=date(2026, 1, 2),
    )


@pytest.mark.parametrize("width", [1280, 390])
def test_see_reward_opens_modal_and_replays_without_requests(
    live_server, club, player, granted, width
):
    session_id = session_cookie(player)
    with sync_playwright() as pw:
        browser, page = new_page(pw, live_server, session_id, width=width)
        try:
            page.goto(f"{live_server.url}/c/{club.slug}/accounts/dashboard/")
            page.wait_for_load_state("networkidle")
            page.get_by_role("link", name="See reward").first.click()
            modal = page.locator("#app-modal [data-fanfare]")
            expect(modal).to_be_visible(timeout=5000)
            expect(page.locator("#app-modal .wm-reward-card").first).to_be_visible(timeout=5000)
            requests = []
            page.on("request", lambda r: requests.append(r.url))
            replay = page.locator("#app-modal").get_by_role("button", name="Replay")
            skip = page.locator("#app-modal").get_by_role("button", name="Skip")
            if skip.count():
                skip.first.click()
            expect(replay.first).to_be_visible(timeout=10000)
            replay.first.click()
            assert requests == []
        finally:
            browser.close()


def test_reduced_motion_shows_cards(live_server, club, player, granted):
    session_id = session_cookie(player)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(reduced_motion="reduce")
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(f"{live_server.url}/c/{club.slug}/accounts/dashboard/")
            page.get_by_role("link", name="See reward").first.click()
            cards = page.locator("#app-modal .wm-reward-card")
            expect(cards.first).to_be_visible(timeout=5000)
            assert cards.count() >= 3
        finally:
            browser.close()


def test_javascript_off_opens_full_page(live_server, club, player, granted):
    session_id = session_cookie(player)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(java_script_enabled=False)
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(f"{live_server.url}/c/{club.slug}/accounts/dashboard/")
            page.get_by_role("link", name="See reward").first.click()
            expect(page.locator(".wm-reward-card").first).to_be_visible()
            assert "/reward/" in page.url
        finally:
            browser.close()


@pytest.mark.story("U2430")
def test_undo_withdraws_grant_notice(live_server, club, game_master, player, reward_request):
    gm_session = session_cookie(game_master)
    player_session = session_cookie(player)
    base = f"{live_server.url}/c/{club.slug}"
    with sync_playwright() as pw:
        browser, gm = new_page(pw, live_server, gm_session)
        try:
            dashboard = context_page(browser, live_server, player_session)
            gm.goto(f"{base}/rewards/requests/{reward_request.pk}/grant/")
            grant = gm.get_by_role("button", name="Grant", exact=True)
            undo = gm.get_by_role("button", name="Undo this grant")
            grant.click()
            expect(undo).to_be_visible()
            dashboard.goto(f"{base}/accounts/dashboard/")
            notices = dashboard.locator("#dashboard-card-notices li").filter(has_text="was granted")
            expect(notices).to_have_count(1)

            undo.click()
            expect(grant).to_be_visible()
            dashboard.reload()
            expect(notices).to_have_count(0)

            grant.click()
            expect(undo).to_be_visible()
            dashboard.reload()
            expect(notices).to_have_count(1)
        finally:
            browser.close()
