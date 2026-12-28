"""Browser tests: a wrap-up keeps a draft on the device.

Run with: pytest -m browser tests/test_form_draft_browser.py
"""

import json
import time
from datetime import UTC, datetime

import pytest
from playwright.sync_api import expect, sync_playwright

from accounts.models import Membership
from play_sessions.models import PlayerRSVP, PlaySession, SessionAttendance
from play_sessions.tables import default_table
from player_characters.models import Character
from tests.browser import open_page, session_cookie

pytestmark = [
    pytest.mark.browser,
    pytest.mark.story("U997"),
    pytest.mark.django_db(transaction=True),
]

DAY = 24 * 60 * 60 * 1000


@pytest.fixture
def wrap(club, game_master, player, other_player):
    session = PlaySession.objects.create(
        club=club,
        title="Raid",
        starts_at=datetime(2024, 6, 1, 18, 0, tzinfo=UTC),
        ends_at=datetime(2024, 6, 1, 22, 0, tzinfo=UTC),
    )
    for user, name in ((player, "Aria"), (other_player, "Bram")):
        m = Membership.objects.get(user=user, club=club)
        PlayerRSVP.objects.create(session=session, member=m, answer="yes")
        char = Character.objects.create(club=club, owner=m, name=name)
        SessionAttendance.objects.create(session=session, character=char, played=True)
    path = f"/c/{club.slug}/sessions/{session.pk}/wrap-up/"
    return {
        "path": path,
        "cookie": session_cookie(game_master),
        "key": f"wrapup:{default_table(session).pk}:{game_master.pk}",
    }


def entries(page):
    return page.evaluate(
        "Object.keys(localStorage).filter(k => k.startsWith('wm-draft:'))"
        ".map(k => [k, localStorage.getItem(k)])"
    )


def reload(page):
    with page.expect_navigation():
        page.reload()
    page.wait_for_load_state("networkidle")


def type_draft(page):
    page.fill("#id_xp_all", "300")
    page.fill("#id_recap", "We beat the lich")
    page.locator("input[type=checkbox][name$='-played']").first.uncheck()


@pytest.mark.parametrize("width", [390, 1280])
def test_restore(live_server, wrap, width):
    with sync_playwright() as pw:
        browser, page = open_page(pw, live_server, wrap["cookie"], wrap["path"], width=width)
        try:
            type_draft(page)
            reload(page)
            expect(page.locator("#id_xp_all")).to_have_value("300")
            expect(page.locator("#id_recap")).to_have_value("We beat the lich")
            expect(page.locator("input[type=checkbox][name$='-played']").first).not_to_be_checked()
            expect(page.get_by_text("Draft restored")).to_be_visible()
            expect(page.locator("#wrapup-give")).to_contain_text("300")
            box = page.get_by_role("button", name="Discard draft").bounding_box()
            if width == 390:
                assert box["height"] >= 44
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        finally:
            browser.close()


def test_nothing_private_is_stored(live_server, wrap):
    with sync_playwright() as pw:
        browser, page = open_page(pw, live_server, wrap["cookie"], wrap["path"])
        try:
            type_draft(page)
            page.locator("[data-wrapup-fold] > summary").first.click()
            search = page.locator("input[type=search][name=q]").first
            search.fill("sword")
            token = page.locator("input[name=csrfmiddlewaretoken]").first.input_value()
            hidden = page.evaluate(
                "Array.from(document.querySelectorAll('form input[type=hidden]'))"
                ".map(e => e.name).filter(Boolean)"
            )
            found = entries(page)
            assert len(found) == 1
            text = found[0][1]
            fields = json.loads(text)["fields"]
            assert "csrfmiddlewaretoken" not in fields
            assert "once_token" not in fields
            assert "q" not in fields
            assert token not in text
            for name in hidden:
                assert name not in fields
        finally:
            browser.close()


def test_discard(live_server, wrap):
    with sync_playwright() as pw:
        browser, page = open_page(pw, live_server, wrap["cookie"], wrap["path"])
        try:
            type_draft(page)
            reload(page)
            page.get_by_role("button", name="Discard draft").click()
            expect(page.locator("#id_recap")).to_have_value("")
            expect(page.locator("input[type=checkbox][name$='-played']").first).to_be_checked()
            expect(page.locator("[data-wm-draft-banner]")).to_have_count(0)
            assert entries(page) == []
            reload(page)
            expect(page.locator("[data-wm-draft-banner]")).to_have_count(0)
        finally:
            browser.close()


def test_save_clears(live_server, wrap):
    with sync_playwright() as pw:
        browser, page = open_page(pw, live_server, wrap["cookie"], wrap["path"])
        try:
            type_draft(page)
            with page.expect_navigation():
                page.get_by_role("button", name="Save wrap-up").click()
            expect(page.get_by_role("heading", name="Wrapped up")).to_be_visible()
            page.wait_for_load_state("networkidle")
            assert entries(page) == []
        finally:
            browser.close()


def test_failed_save_keeps_draft_on_swapped_form(live_server, wrap):
    with sync_playwright() as pw:
        browser, page = open_page(pw, live_server, wrap["cookie"], wrap["path"])
        try:
            page.evaluate(
                """() => {
                  localStorage.setItem('wm-draft:probe', JSON.stringify({
                    v: 1, saved: Date.now(), url: location.pathname, submitted: true,
                    fields: {note: 'kept'}}));
                  const form = document.createElement('form');
                  form.method = 'post';
                  form.setAttribute('data-wm-draft-key', 'probe');
                  form.innerHTML = '<ul class="errorlist"><li>Bad</li></ul>'
                    + '<input name="note" value="server">';
                  document.body.appendChild(form);
                  document.dispatchEvent(new Event('htmx:afterSettle'));
                }"""
            )
            expect(page.locator("form[data-wm-draft-key=probe] input")).to_have_value("kept")
            assert any(k == "wm-draft:probe" for k, _ in entries(page))
        finally:
            browser.close()


def test_old_entries_dropped(live_server, wrap):
    with sync_playwright() as pw:
        browser, page = open_page(pw, live_server, wrap["cookie"], wrap["path"])
        try:
            old = int(time.time() * 1000) - 8 * DAY
            page.evaluate(
                """(args) => localStorage.setItem(args.k, JSON.stringify({
                  v: 1, saved: args.old, url: '/x', submitted: false,
                  fields: {recap: 'stale'}}))""",
                {"k": f"wm-draft:{wrap['key']}", "old": old},
            )
            reload(page)
            assert entries(page) == []
            expect(page.locator("[data-wm-draft-banner]")).to_have_count(0)
        finally:
            browser.close()


def test_clear_flag(live_server, wrap):
    with sync_playwright() as pw:
        browser, page = open_page(pw, live_server, wrap["cookie"], wrap["path"])
        try:
            page.evaluate(
                """() => localStorage.setItem('wm-draft:gone', JSON.stringify({
                  v: 1, saved: Date.now(), url: '/x', submitted: false, fields: {}}))"""
            )

            def add_flag(route):
                response = route.fetch()
                body = response.text().replace(
                    "</body>", '<div data-wm-draft-clear="gone"></div></body>'
                )
                route.fulfill(response=response, body=body)

            page.route("**/wrap-up/", add_flag)
            reload(page)
            assert entries(page) == []
        finally:
            browser.close()
