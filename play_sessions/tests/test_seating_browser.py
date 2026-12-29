"""Table selection and attendance on the phone seating page."""

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone
from playwright.sync_api import expect, sync_playwright

from play_sessions.models import PlayerRSVP, PlaySession, SessionTable
from tests.browser import open_page, session_cookie


@pytest.mark.story("U2363")
@pytest.mark.browser
@pytest.mark.django_db(transaction=True)
def test_pick_table_and_clear_attendance(live_server, club, game_master, character):
    session = PlaySession.objects.create(
        club=club, title="Night", starts_at=timezone.now() - timedelta(hours=3)
    )
    PlayerRSVP.objects.create(session=session, member=character.owner, answer=PlayerRSVP.Answer.YES)
    table = SessionTable.objects.create(session=session, gm=game_master, name="Alpha")
    path = reverse("play_sessions:seating", args=[club.slug, session.pk])
    cookie = session_cookie(game_master)
    with sync_playwright() as pw:
        browser, page = open_page(pw, live_server, cookie, path, width=375)
        try:
            came = page.get_by_role("checkbox", name="Aria came")
            choice = page.get_by_label("Table for Aria")
            status = page.locator("#seating-status")
            expect(came).not_to_be_checked()
            choice.select_option(str(table.pk))
            expect(came).to_be_checked()
            expect(status).to_have_text("Aria marked present.")
            came.uncheck()
            expect(choice).to_have_value("")
            expect(status).to_have_text("Aria marked absent. Table cleared.")
            choice.select_option(str(table.pk))
            page.get_by_role("button", name="Save seating").click()
            expect(page.get_by_text("Seating saved: 1 character at 1 table.")).to_be_visible()
        finally:
            browser.close()
