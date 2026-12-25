"""Session reminders still go out when the mail run is late."""

from datetime import timedelta

import pytest
from django.utils import timezone

from accounts.models import Club, Membership, User
from mail.models import ClubMailSettings, EmailMessage, NoticeSent
from mail.reminders import send_reminders
from play_sessions.models import PlaySession
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("U442")]


@pytest.fixture
def club():
    club = Club.objects.create(name="Late Club", slug="late-club", timezone="UTC")
    for i in range(2):
        user = User.objects.create_user(
            email=f"late{i}@test.com", password="pass12345678", display_name=f"Late {i}"
        )
        membership = Membership.objects.create(user=user, club=club)
        Character.objects.create(club=club, owner=membership, name=f"Hero {i}")
    return club


def _session(club, starts_at, cancelled=False):
    return PlaySession.objects.create(
        club=club,
        title="Late",
        starts_at=starts_at,
        ends_at=starts_at + timedelta(hours=3),
        cancelled=cancelled,
    )


def _keys():
    return sorted(NoticeSent.objects.filter(kind="reminder").values_list("key", flat=True))


def _reminders():
    return EmailMessage.objects.filter(kind=EmailMessage.Kind.REMINDER).count()


def test_late_run_sends_once(club):
    ClubMailSettings.objects.create(club=club, reminder_days=[3])
    now = timezone.now()
    s = _session(club, now + timedelta(days=3) - timedelta(minutes=30))
    send_reminders(now=now)
    assert _reminders() == 2
    send_reminders(now=now + timedelta(minutes=1))
    assert _reminders() == 2
    assert set(_keys()) == {f"{s.id}:3"}


def test_no_settings_row_uses_default(club):
    now = timezone.now()
    _session(club, now + timedelta(days=2))
    send_reminders(now=now)
    assert _reminders() == 2
    assert not ClubMailSettings.objects.filter(club=club).exists()


def test_tightest_window_only(club):
    ClubMailSettings.objects.create(club=club, reminder_days=[7, 3, 1])
    now = timezone.now()
    s = _session(club, now + timedelta(days=2))
    send_reminders(now=now)
    assert _reminders() == 2
    assert set(_keys()) == {f"{s.id}:3"}
    send_reminders(now=s.starts_at - timedelta(hours=12))
    assert _reminders() == 4
    assert set(_keys()) == {f"{s.id}:3", f"{s.id}:1"}


def test_session_outside_largest_window(club):
    ClubMailSettings.objects.create(club=club, reminder_days=[7, 3, 1])
    now = timezone.now()
    _session(club, now + timedelta(days=8))
    send_reminders(now=now)
    assert _reminders() == 0


def test_started_and_cancelled_sessions(club):
    now = timezone.now()
    _session(club, now - timedelta(minutes=5))
    _session(club, now + timedelta(days=1), cancelled=True)
    send_reminders(now=now)
    assert _reminders() == 0


def test_existing_notice_key_stops_resend(club):
    now = timezone.now()
    s = _session(club, now + timedelta(days=2))
    for m in Membership.objects.filter(club=club):
        NoticeSent.objects.create(kind="reminder", key=f"{s.id}:3", user=m.user)
    send_reminders(now=now)
    assert _reminders() == 0
