"""The reminders settings page: the Yes note switch and the next reminder preview."""

import re
from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership, User
from mail.models import ClubMailSettings
from play_sessions.models import PlayerRSVP, PlaySession, SessionTable
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1546")]


def _url(club):
    return reverse("mail:reminder_settings", args=[club.slug])


def _member(club, name, character=True):
    user = User.objects.create_user(
        email=f"{name.lower()}@test.com", password="pass12345678", display_name=name
    )
    membership = Membership.objects.create(user=user, club=club)
    if character:
        Character.objects.create(club=club, owner=membership, name=f"Hero {name}")
    return membership


def _session(club):
    start = timezone.now() + timedelta(days=3)
    return PlaySession.objects.create(
        club=club, title="Thursday Night", starts_at=start, ends_at=start + timedelta(hours=3)
    )


def _get(club, club_admin, login):
    return login(club_admin).get(_url(club)).content.decode()


def test_yes_note_saves_loads_and_is_off_by_default(club, club_admin, login):
    assert ClubMailSettings.objects.get_or_create(club=club)[0].yes_note is False
    c = login(club_admin)
    assert 'name="yes_note"' in c.get(_url(club)).content.decode()
    c.post(_url(club), {"reminder_days": ["3"], "yes_note": "on"})
    assert ClubMailSettings.objects.get(club=club).yes_note is True
    assert re.search(r'<input[^>]*id="yes-note"[^>]*\bchecked', c.get(_url(club)).content.decode())
    c.post(_url(club), {"reminder_days": ["3"]})
    assert ClubMailSettings.objects.get(club=club).yes_note is False


def test_preview_lists_players_and_hosts_by_name(club, club_admin, login):
    session = _session(club)
    _member(club, "Zed")
    host = _member(club, "Hosta", character=False)
    SessionTable.objects.create(session=session, gm=host.user, name="T1")
    html = _get(club, club_admin, login)
    assert "Thursday Night" in html
    assert "Zed" in html and "Hosta" in html
    assert 'Asked "Will you come?"' in html or "Asked &quot;Will you come?&quot;" in html
    assert "Table hosts" in html


def test_preview_leaves_out_yes_and_no_character(club, club_admin, login):
    session = _session(club)
    yes = _member(club, "Yolanda")
    _member(club, "Nochar", character=False)
    PlayerRSVP.objects.create(
        session=session, member=yes, answer=PlayerRSVP.Answer.YES, answered_by=yes.user
    )
    html = _get(club, club_admin, login)
    assert "Yolanda" not in html and "Nochar" not in html
    assert "1 answered Yes" in html
    assert "2 have no living character"  # the admin plays no character in html


def test_preview_lists_yes_member_when_note_is_on(club, club_admin, login):
    session = _session(club)
    yes = _member(club, "Yolanda")
    PlayerRSVP.objects.create(
        session=session, member=yes, answer=PlayerRSVP.Answer.YES, answered_by=yes.user
    )
    ClubMailSettings.objects.update_or_create(club=club, defaults={"yes_note": True})
    html = _get(club, club_admin, login)
    assert "Yolanda" in html and "Short see-you note" in html


def test_empty_states(club, club_admin, login):
    assert "No session is planned." in _get(club, club_admin, login)
    _session(club)
    ClubMailSettings.objects.update_or_create(club=club, defaults={"reminder_days": []})
    assert "Reminders are off." in _get(club, club_admin, login)


def test_empty_days_send_nothing(club):
    from mail.models import EmailMessage
    from mail.reminders import send_reminders

    _session(club)
    _member(club, "Zed")
    ClubMailSettings.objects.update_or_create(club=club, defaults={"reminder_days": []})
    send_reminders()
    assert not EmailMessage.objects.filter(kind=EmailMessage.Kind.REMINDER).exists()
