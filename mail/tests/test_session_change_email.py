"""U1537: the session changed email covers start, end and location, and says what changed."""

import time
import uuid
from datetime import timedelta

import pytest
from django.core.cache import cache
from django.test import override_settings
from django.utils import timezone

from accounts.models import Club, Membership, User
from mail.hooks_reminders import change_notice_skipped
from mail.models import EmailMessage
from play_sessions.models import PlaySession

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1537")]

NOON = 1_800_000_000 - (1_800_000_000 % 86400) + 12 * 3600


@pytest.fixture(autouse=True)
def clock(settings, monkeypatch):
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


def _world(days=3, location="Library"):
    club = Club.objects.create(name="Change Club", slug="change-club", timezone="America/New_York")
    for name in ("a", "b"):
        user = User.objects.create_user(email=f"{name}@example.com", password="pw")
        Membership.objects.create(user=user, club=club)
    start = timezone.now() + timedelta(days=days)
    session = PlaySession.objects.create(
        club=club,
        title="Vault Run",
        starts_at=start,
        ends_at=start + timedelta(hours=3),
        location=location,
    )
    return session


def _changes():
    return EmailMessage.objects.filter(kind=EmailMessage.Kind.CHANGE)


def test_location_change_sends_the_email_with_the_change_line():
    session = _world()
    session.location = "Grange Hall"
    session.save()
    assert _changes().count() == 2
    payload = _changes().first().payload
    assert "Location changed from Library to Grange Hall." in payload.text
    assert "Location changed from Library to Grange Hall." in payload.html


def test_end_change_sends_the_email_with_the_end_line():
    session = _world()
    session.ends_at = session.ends_at + timedelta(hours=1)
    session.save()
    assert _changes().count() == 2
    payload = _changes().first().payload
    assert "End changed from" in payload.text
    assert "End changed from" in payload.html


def test_end_added_and_removed():
    session = _world()
    session.ends_at = None
    session.save()
    assert "End time removed." in _changes().first().payload.text
    session.ends_at = session.starts_at + timedelta(hours=2)
    session.save()
    assert any("End time added:" in m.payload.text for m in _changes())


def test_location_added_and_removed():
    session = _world(location="")
    session.location = "Grange Hall"
    session.save()
    assert "Location added: Grange Hall." in _changes().first().payload.text
    _changes().delete()
    session.location = ""
    session.save()
    assert "Location removed (was Grange Hall)." in _changes().first().payload.text


def test_start_change_still_sends_the_email():
    session = _world()
    session.starts_at = session.starts_at + timedelta(days=1)
    session.ends_at = session.ends_at + timedelta(days=1)
    session.save()
    assert _changes().count() == 2
    text = _changes().first().payload.text
    assert "Start changed from" in text
    assert "This session has changed:" in text


def test_start_and_location_in_one_save_send_one_email_with_both_lines():
    session = _world()
    session.starts_at = session.starts_at + timedelta(days=1)
    session.ends_at = session.ends_at + timedelta(days=1)
    session.location = "Grange Hall"
    session.save()
    assert _changes().count() == 2
    text = _changes().first().payload.text
    assert "Start changed from" in text
    assert "Location changed from Library to Grange Hall." in text


def test_title_and_notes_changes_send_nothing():
    session = _world()
    session.title = "Other Title"
    session.notes = "New notes"
    session.save()
    assert _changes().count() == 0


def test_location_that_differs_only_by_end_spaces_sends_nothing():
    session = _world()
    session.location = "Library  "
    session.save()
    assert _changes().count() == 0


def test_session_that_already_started_sends_nothing():
    session = _world(days=-1)
    session.location = "Grange Hall"
    session.save()
    assert _changes().count() == 0


def test_two_different_location_changes_both_send_and_the_fourth_is_stopped():
    session = _world()
    session.location = "Grange Hall"
    session.save()
    session.location = "Tavern"
    session.save()
    assert _changes().count() == 4
    session.location = "Barn"
    session.save()
    assert _changes().count() == 6
    session.location = "Mill"
    session.save()
    assert _changes().count() == 6
    assert change_notice_skipped(session)


def test_location_with_markup_is_escaped_in_the_html():
    session = _world()
    session.location = "<b>Hall</b>"
    session.save()
    html = _changes().first().payload.html
    assert "<b>Hall</b>" not in html
    assert "&lt;b&gt;Hall&lt;/b&gt;" in html
