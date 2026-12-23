"""U1016: a session sends at most a few start time change emails a day."""

import time
import uuid
from datetime import timedelta

import pytest
from django.core.cache import cache
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from mail.hooks_reminders import change_notice_skipped
from mail.models import EmailMessage
from mail.tests.test_reminders import _make_club_and_members, _make_session

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1016")]

NOON = 1_800_000_000 - (1_800_000_000 % 86400) + 12 * 3600


@pytest.fixture(autouse=True)
def clock(monkeypatch, settings):
    settings.MAIL_ENABLED = True
    settings.DEMO_MODE = False
    state = {"now": float(NOON)}
    monkeypatch.setattr(time, "time", lambda: state["now"])
    caches = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": uuid.uuid4().hex,
        }
    }
    with override_settings(CACHES=caches):
        cache.clear()
        yield state


def _edit(client, club, session, minutes):
    """Move the session start by the given minutes through the edit view."""
    start = session.starts_at + timedelta(minutes=minutes)
    local = timezone.localtime(start, timezone.zoneinfo.ZoneInfo(club.timezone))
    data = {
        "title": session.title,
        "date": local.date().isoformat(),
        "start_time": local.strftime("%H:%M"),
        "end_time": "",
        "location": session.location,
        "notes": "",
    }
    url = reverse("play_sessions:session_edit", args=[club.slug, session.pk])
    response = client.post(url, data, follow=True)
    session.refresh_from_db()
    return response


def _changes():
    return EmailMessage.objects.filter(kind=EmailMessage.Kind.CHANGE)


def _text(response):
    return " ".join(str(m) for m in response.context["messages"])


def test_fourth_change_saves_time_but_sends_no_email(client):
    data = _make_club_and_members("lim")
    club = data["club"]
    session = _make_session(club, data["admin_membership"])
    client.force_login(data["admin_user"])
    for _ in range(3):
        response = _edit(client, club, session, 1)
        assert "not emailed" not in _text(response)
    sent = _changes().count()
    assert sent > 0
    moved = session.starts_at

    response = _edit(client, club, session, 1)

    assert session.starts_at == moved + timedelta(minutes=1)
    assert _changes().count() == sent
    assert "Session updated." in _text(response)
    assert "Members were not emailed about this change" in _text(response)


def test_other_session_and_next_day_still_send(client, clock):
    data = _make_club_and_members("lim2")
    club = data["club"]
    session = _make_session(club, data["admin_membership"])
    other = _make_session(club, data["admin_membership"], title="Other")
    client.force_login(data["admin_user"])
    for _ in range(4):
        _edit(client, club, session, 1)
    before = _changes().count()

    response = _edit(client, club, other, 1)
    assert "not emailed" not in _text(response)
    assert _changes().count() > before

    clock["now"] += 86400
    before = _changes().count()
    response = _edit(client, club, session, 1)
    assert "not emailed" not in _text(response)
    assert _changes().count() > before


def test_change_notice_skipped_false_after_allowed_change():
    data = _make_club_and_members("lim3")
    session = _make_session(data["club"], data["admin_membership"])
    session.starts_at += timedelta(hours=1)
    session.ends_at += timedelta(hours=1)
    session.save()
    assert change_notice_skipped(session) is False
