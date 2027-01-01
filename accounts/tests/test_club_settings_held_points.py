from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.features import set_feature
from downtime.models import ClearedHeldPoints, DowntimePointEntry
from play_sessions.models import PlaySession, SessionAward, SessionRsvpAward
from quests.models import Quest, QuestCompletion

pytestmark = pytest.mark.story("U2442")


@pytest.fixture
def settings_url(club):
    return reverse("accounts:club_settings", args=[club.slug])


@pytest.fixture
def quest_hold(club, character):
    today = timezone.localdate()
    quest = Quest.objects.create(club=club, name="The tower", start_date=today)
    return QuestCompletion.objects.create(
        quest=quest, character=character, date=today, held_downtime_points=5
    )


@pytest.mark.django_db
def test_admin_pays_quest_once(club_admin_client, settings_url, quest_hold):
    page = club_admin_client.get(settings_url)
    assert page.status_code == 200
    assert "Quest rewards: 5 points for 1 character" in page.text
    assert "Reward for quest The tower" in page.text
    assert 'name="pay" value="quests" checked' in page.text
    assert not DowntimePointEntry.objects.exists()

    data = {"form": "held_points", "pay": ["quests", "unknown"]}
    result = club_admin_client.post(settings_url, data, follow=True)
    assert result.redirect_chain == [(settings_url, 302)]
    assert "Paid Quest rewards" in result.text
    assert "Confirm held points" not in result.text
    quest_hold.refresh_from_db()
    assert quest_hold.held_downtime_points == 0

    again = club_admin_client.post(settings_url, data, follow=True)
    assert "No held points to pay" in again.text
    assert DowntimePointEntry.objects.get().delta == 5


@pytest.mark.django_db
def test_admin_clears_unticked_quest(club_admin_client, settings_url, quest_hold, club_admin):
    result = club_admin_client.post(settings_url, {"form": "held_points"}, follow=True)
    assert "Cleared Quest rewards" in result.text
    assert "Confirm held points" not in result.text
    assert ClearedHeldPoints.objects.get().cleared_by == club_admin
    assert not DowntimePointEntry.objects.exists()


@pytest.mark.django_db
def test_gm_cannot_view_or_pay(login, game_master, settings_url, quest_hold):
    client = login(game_master)
    page = client.get(settings_url)
    assert page.status_code == 403
    assert "The tower" not in page.text
    assert client.post(settings_url, {"form": "held_points", "pay": "quests"}).status_code == 403
    quest_hold.refresh_from_db()
    assert quest_hold.held_downtime_points == 5
    assert not DowntimePointEntry.objects.exists()


@pytest.mark.django_db
def test_downtime_off(club, club_admin_client, settings_url, quest_hold):
    set_feature(club, "downtime", False)
    assert "Confirm held points" not in club_admin_client.get(settings_url).text
    assert club_admin_client.post(settings_url, {"form": "held_points"}).status_code == 403
    quest_hold.refresh_from_db()
    assert quest_hold.held_downtime_points == 5


@pytest.mark.django_db
def test_automatic_rsvp_and_unpaid_correction(club, character, club_admin_client, settings_url):
    now = timezone.now()
    future = PlaySession.objects.create(
        club=club, title="Forest", starts_at=now + timedelta(days=1)
    )
    SessionRsvpAward.objects.create(session=future, character=character, held_points=1)
    past = PlaySession.objects.create(club=club, title="Lake", starts_at=now - timedelta(days=1))
    SessionAward.objects.create(session=past, character=character, points=4, held_points=1)

    page = club_admin_client.get(settings_url)
    assert 'value="upcoming_rsvp"' not in page.text
    assert "RSVPs for upcoming sessions: 1 point for 1 character" in page.text
    assert "takes back 3 points" in page.text
    result = club_admin_client.post(
        settings_url, {"form": "held_points", "pay": "attendance"}, follow=True
    )
    assert "Paid RSVPs for upcoming sessions" in result.text
    assert "still held" in result.text
    assert "Confirm held points" in result.text
    assert DowntimePointEntry.objects.get().delta == 1


def _past_correction(club, character, held):
    past = PlaySession.objects.create(
        club=club, title="Lake", starts_at=timezone.now() - timedelta(days=1)
    )
    SessionAward.objects.create(session=past, character=character, points=4, held_points=held)


@pytest.mark.django_db
def test_negative_line_reads_as_taking_back(
    club, character, club_admin_client, settings_url, quest_hold
):
    _past_correction(club, character, 3)
    text = club_admin_client.get(settings_url).text
    assert "Attendance at past sessions: takes back 1 point from 1 character" in text
    assert "Show details for attendance at past sessions" in text
    assert "This includes a correction" not in text
    assert "too few points" not in text


@pytest.mark.django_db
def test_stuck_correction_shows_reason(
    club, character, club_admin_client, settings_url, quest_hold
):
    _past_correction(club, character, 1)
    text = club_admin_client.get(settings_url).text
    assert f"{character.name} has too few points for this correction" in text
    assert "If you untick this line, we drop the correction." in text


@pytest.mark.django_db
def test_correction_covered_by_rsvp_shows_no_warning(
    club, character, club_admin_client, settings_url
):
    future = PlaySession.objects.create(
        club=club, title="Forest", starts_at=timezone.now() + timedelta(days=1)
    )
    SessionRsvpAward.objects.create(session=future, character=character, held_points=1)
    _past_correction(club, character, 3)
    text = club_admin_client.get(settings_url).text
    assert "Show details for RSVPs for upcoming sessions" in text
    assert "too few points" not in text


@pytest.mark.browser
def test_notice_fits_phone(live_server, club_admin, quest_hold, settings_url):
    from playwright.sync_api import sync_playwright

    from tests.browser import open_page, session_cookie

    quest_hold.quest.name = "Tower" * 16
    quest_hold.quest.save()
    session = session_cookie(club_admin)
    with sync_playwright() as pw:
        browser, page = open_page(pw, live_server, session, settings_url, width=375, height=812)
        try:
            notice = page.locator("#held-points")
            assert notice.get_by_role("checkbox").is_checked()
            text_x = notice.locator("p").last.bounding_box()["x"]
            box_x = notice.get_by_role("checkbox").bounding_box()["x"]
            assert abs(text_x - box_x) <= 1
            notice.locator("summary").click()
            assert notice.locator("li").is_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            notice.get_by_role("checkbox").uncheck()
            notice.get_by_role("button", name="Confirm held points").click()
            page.get_by_text("Cleared Quest rewards", exact=False).wait_for()
            assert notice.count() == 0
        finally:
            browser.close()
