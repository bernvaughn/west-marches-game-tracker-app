"""Browser test: Save attendance works the first time on a started session.

Run with: pytest -m browser play_sessions/tests/test_attendance_browser.py
"""

from datetime import timedelta

import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone
from playwright.sync_api import expect, sync_playwright

from accounts.models import Membership, User
from play_sessions.models import (
    AttendanceHint,
    PlayerRSVP,
    PlaySession,
    SessionAttendance,
    SessionTable,
)
from player_characters.models import Character

pytestmark = [
    pytest.mark.browser,
    pytest.mark.story("U1061"),
    pytest.mark.django_db(transaction=True),
]


@pytest.mark.parametrize("extra_table", [False, True])
def test_save_attendance_first_time(club, game_master, live_server, extra_table, monkeypatch):
    # Playwright's sync API runs an event loop; the ORM asserts below need this.
    monkeypatch.setenv("DJANGO_ALLOW_ASYNC_UNSAFE", "true")
    session = PlaySession.objects.create(
        club=club, title="Night", starts_at=timezone.now() - timedelta(hours=2)
    )
    table = SessionTable.objects.create(session=session, gm=game_master) if extra_table else None
    chars = []
    for email, name in (("a@example.com", "Aria"), ("b@example.com", "Bram")):
        member = Membership.objects.create(
            user=User.objects.create_user(email, password="pw", display_name=name), club=club
        )
        PlayerRSVP.objects.create(session=session, member=member, answer="yes")
        chars.append(Character.objects.create(name=name, club=club, owner=member))
    aria, bram = chars

    url = reverse("play_sessions:attendance", args=[club.slug, session.pk])
    if table:
        url += f"?table={table.pk}"
    client = Client()
    client.force_login(game_master)
    cookie = client.cookies["sessionid"].value

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 390, "height": 844})
        context.add_cookies([{"name": "sessionid", "value": cookie, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(f"{live_server.url}{url}")
            bring = page.get_by_role("button", name="Bring this character").first
            row_width = page.locator(".wm-attendance-row").first.bounding_box()["width"]
            assert bring.bounding_box()["width"] < row_width / 3

            bring.click()
            bringing = page.get_by_role("button", name="Bringing")
            expect(bringing).to_have_count(1)
            assert page.url.endswith(url)
            assert AttendanceHint.objects.filter(session=session).count() == 1
            bringing.click()
            expect(page.get_by_role("button", name="Bringing")).to_have_count(0)
            assert not AttendanceHint.objects.filter(session=session).exists()

            page.get_by_label("Aria played").check()
            page.get_by_role("button", name="Save attendance").click()
            expect(page.get_by_text("Attendance saved.")).to_be_visible()
            seat = SessionAttendance.objects.get(character=aria)
            assert seat.played
            if table:
                assert seat.table == table
            assert not SessionAttendance.objects.filter(character=bram, played=True).exists()
        finally:
            browser.close()
