"""Scheduled jobs skip an off feature and resume when it is on (U234).

``send_reminders`` skips clubs with sessions off. Reminders are not deleted;
sessions still in the window send once sessions are back on.
"""

from datetime import timedelta

import pytest
from django.utils import timezone

from accounts.features import set_feature
from accounts.models import Club, Membership, User
from mail.models import ClubMailSettings, EmailMessage, EmailPreference
from mail.reminders import send_reminders
from play_sessions.models import PlaySession
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("U234")]


def _make_club(slug, sessions_off):
    club = Club.objects.create(name=f"Club {slug}", slug=slug, timezone="America/New_York")
    ClubMailSettings.objects.create(club=club)
    if sessions_off:
        set_feature(club, "sessions", False)
    return club


def _make_members(club):
    memberships = []
    for i in range(3):
        user = User.objects.create_user(
            email=f"user{i}@{club.slug}.example.com", password="pw", display_name=f"User {i}"
        )
        membership = Membership.objects.create(user=user, club=club)
        EmailPreference.objects.create(
            membership=membership, kind=EmailPreference.Kind.REMINDER, enabled=True
        )
        Character.objects.create(club=club, owner=membership, name=f"Hero {i}")
        memberships.append(membership)
    return memberships


def _make_session(club, gm_membership, days_from_now=3):
    now = timezone.now()
    return PlaySession.objects.create(
        club=club,
        title="Test Session",
        starts_at=now + timedelta(days=days_from_now),
        ends_at=now + timedelta(days=days_from_now, hours=3),
        cancelled=False,
    )


def test_send_reminders_skips_sessions_off_club():
    """With sessions off, no reminders are queued for that club."""
    club_off = _make_club("off", True)
    club_on = _make_club("on", False)
    _make_members(club_off)
    _make_members(club_on)
    _make_session(club_off, None)
    _make_session(club_on, None)

    send_reminders()

    messages = EmailMessage.objects.filter(kind=EmailMessage.Kind.REMINDER)
    assert messages.count() == 3  # only the sessions-on club
    assert {m.club_id for m in messages} == {club_on.pk}


def test_send_reminders_sends_after_switch_on():
    """Reminders are not deleted; they send once sessions are back on."""
    club_off = _make_club("off", True)
    club_on = _make_club("on", False)
    _make_members(club_off)
    _make_members(club_on)
    _make_session(club_off, None)
    _make_session(club_on, None)

    send_reminders()
    assert EmailMessage.objects.filter(kind=EmailMessage.Kind.REMINDER).count() == 3

    set_feature(club_off, "sessions", True)
    send_reminders()

    messages = EmailMessage.objects.filter(kind=EmailMessage.Kind.REMINDER)
    assert messages.count() == 6  # both clubs now
    assert {m.club_id for m in messages} == {club_off.pk, club_on.pk}
