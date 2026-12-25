"""Tests for the what's-new email job (U1012)."""

import re
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import pytest
from django.urls import reverse

from accounts.features import set_feature
from accounts.models import Club, Membership, User
from mail.jobs import registered_jobs
from mail.models import (
    ClubMailSettings,
    DoNotEmail,
    EmailMessage,
    EmailPreference,
    NoticeSent,
)
from mail.whats_new import send_whats_new
from play_sessions.models import PlaySession, SessionWrapup
from quests.models import Quest

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1012")]

# Session on Mar 1 at noon UTC (UTC club), N = 3, so due Mar 4 09:00.
START = datetime(2026, 3, 1, 12, tzinfo=UTC)
DUE = datetime(2026, 3, 4, 9, tzinfo=UTC)
LAST_SEEN = datetime(2026, 2, 20, 12, tzinfo=UTC)


@pytest.fixture
def town():
    club = Club.objects.create(name="Digest Club", slug="digest-club", timezone="UTC")
    ClubMailSettings.objects.create(club=club, whats_new_days=3)
    admin = User.objects.create_user(email="gm@test.com", password="pass12345678")
    Membership.objects.create(user=admin, club=club, is_club_admin=True, last_seen=LAST_SEEN)
    _member(club, "p1")
    return club


def _member(club, name="p1", **extra):
    user = User.objects.create_user(email=f"{name}@test.com", password="pass12345678")
    return Membership.objects.create(user=user, club=club, last_seen=LAST_SEEN, **extra)


def _played(club, start=START, **extra):
    session = PlaySession.objects.create(club=club, title="Game", starts_at=start, **extra)
    SessionWrapup.objects.create(session=session, created_by=club.memberships.first().user)
    return session


def _new_quest(club, name="Fresh quest"):
    return Quest.objects.create(club=club, name=name, start_date=datetime(2026, 3, 2).date())


def _digests():
    return EmailMessage.objects.filter(kind=EmailMessage.Kind.DIGEST)


def test_sends_once_at_due_time(town):
    session = _played(town)
    _new_quest(town)
    send_whats_new(now=DUE - timedelta(minutes=1))
    assert _digests().count() == 0
    send_whats_new(now=DUE)
    assert _digests().count() == 2
    assert set(NoticeSent.objects.values_list("key", flat=True)) == {str(session.pk)}
    send_whats_new(now=DUE + timedelta(hours=1))
    assert _digests().count() == 2


def test_club_timezone_sets_due_time(town):
    town.timezone = "America/New_York"
    town.save()
    _played(town, start=datetime(2026, 3, 1, 15, tzinfo=UTC))
    _new_quest(town)
    send_whats_new(now=datetime(2026, 3, 4, 13, 59, tzinfo=UTC))
    assert _digests().count() == 0
    send_whats_new(now=datetime(2026, 3, 4, 14, 0, tzinfo=UTC))
    assert _digests().count() == 2


def test_setting_empty_sends_nothing(town):
    ClubMailSettings.objects.filter(club=town).update(whats_new_days=None)
    _played(town)
    _new_quest(town)
    send_whats_new(now=DUE)
    assert _digests().count() == 0


def test_unplayed_cancelled_and_undone_sessions_send_nothing(town):
    _new_quest(town)
    PlaySession.objects.create(club=town, title="Plain", starts_at=START)
    _played(town, start=START + timedelta(hours=1), cancelled=True)
    undone = _played(town, start=START + timedelta(hours=2))
    SessionWrapup.objects.filter(session=undone).update(undone_at=START)
    send_whats_new(now=DUE + timedelta(days=1))
    assert _digests().count() == 0


def test_later_session_within_two_days_blocks(town):
    _played(town)
    _new_quest(town)
    PlaySession.objects.create(club=town, title="Next", starts_at=DUE + timedelta(days=1, hours=23))
    send_whats_new(now=DUE)
    assert _digests().count() == 0


def test_member_with_nothing_to_list_gets_nothing(town):
    _played(town)
    _new_quest(town)
    quiet = _member(town, "quiet")
    Membership.objects.filter(pk=quiet.pk).update(last_seen=datetime(2026, 3, 3, tzinfo=UTC))
    send_whats_new(now=DUE)
    assert not _digests().filter(to_address="quiet@test.com").exists()
    assert not NoticeSent.objects.filter(user=quiet.user).exists()
    assert _digests().count() == 2


def test_only_latest_played_session_counts(town):
    _played(town, start=START - timedelta(days=30))
    newer = _played(town)
    _new_quest(town)
    send_whats_new(now=DUE)
    assert set(NoticeSent.objects.values_list("key", flat=True)) == {str(newer.pk)}


def test_ineligible_members_get_nothing(town):
    _played(town)
    _new_quest(town)
    optout = _member(town, "optout")
    EmailPreference.objects.create(
        membership=optout, kind=EmailPreference.Kind.DIGEST, enabled=False
    )
    _member(town, "blocked")
    DoNotEmail.objects.create(address="blocked@test.com")
    unconfirmed = _member(town, "unconfirmed")
    User.objects.filter(pk=unconfirmed.user_id).update(email_unconfirmed_since=START)
    gone = _member(town, "gone")
    Membership.objects.filter(pk=gone.pk).update(deactivated_at=START)
    send_whats_new(now=DUE)
    assert set(_digests().values_list("to_address", flat=True)) == {"gm@test.com", "p1@test.com"}


def test_sessions_feature_off_sends_nothing(town):
    _played(town)
    _new_quest(town)
    set_feature(town, "sessions", False)
    send_whats_new(now=DUE)
    assert _digests().count() == 0


def test_refused_queue_records_nothing_and_retries(town):
    _played(town)
    _new_quest(town)
    with patch("mail.whats_new.queue_email") as fake:
        fake.return_value.status = "refused"
        fake.return_value.message = None
        send_whats_new(now=DUE)
    assert NoticeSent.objects.count() == 0
    send_whats_new(now=DUE)
    assert _digests().count() == 2


def test_content_and_unsubscribe(town, client):
    _played(town)
    for i in range(7):
        _new_quest(town, f"Quest {i}")
    Quest.objects.create(
        club=town,
        name="Closing",
        start_date=datetime(2026, 1, 1).date(),
        end_date=datetime(2026, 3, 6).date(),
    )
    send_whats_new(now=DUE)
    mail = _digests().get(to_address="gm@test.com")
    text, html = mail.payload.text, mail.payload.html
    assert mail.subject == "What's new in Digest Club"
    for body in (text, html):
        assert "New" in body and "Ending soon" in body
        assert "and 2 more" in body
        assert "Closing" in body
        assert "/mail/unsubscribe/" in body
    assert text.count("Quest ") == 5
    town_path = reverse("shops:index", kwargs={"club_slug": town.slug})
    assert text.count(town_path) == 1
    assert html.count('href="http') >= 2 and html.count(town_path) == 1
    assert html.count("See what&#x27;s new") + html.count("See what's new") == 1
    link = re.search(r"https?://\S*?(/mail/unsubscribe/[^\s\"<]+)", text).group(1)
    page = client.get(link)
    assert "what's-new emails" in page.content.decode().replace("&#x27;", "'")
    client.post(link)
    pref = EmailPreference.objects.get(membership__user__email="gm@test.com", kind="digest")
    assert pref.enabled is False


def test_job_is_registered():
    import mail.whats_new  # noqa: F401

    assert "send_whats_new" in dict(registered_jobs())


@pytest.mark.story("U1024")
def test_never_visited_member_gets_items_since_joining(town):
    Membership.objects.filter(club=town).update(
        last_seen=None, created=datetime(2026, 2, 1, tzinfo=UTC)
    )
    _played(town)
    _new_quest(town)
    send_whats_new(now=DUE)
    assert _digests().count() == 2
