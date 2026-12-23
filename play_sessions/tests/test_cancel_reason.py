"""U950: a GM can add a reason when cancelling a session."""

from datetime import UTC, timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from play_sessions.feed import build_ics
from play_sessions.models import PlaySession

pytestmark = [pytest.mark.django_db, pytest.mark.story("U950")]


@pytest.fixture
def session(club):
    return PlaySession.objects.create(
        club=club, title="June Library D&D", starts_at=timezone.now() + timedelta(days=3)
    )


def _url(name, club, session):
    return reverse(f"play_sessions:{name}", args=[club.slug, session.pk])


def _cancel(client, club, session, reason):
    return client.post(_url("session_cancel", club, session), {"reason": reason})


def test_cancel_with_reason(club, game_master, session, login):
    _cancel(login(game_master), club, session, "  I made two. Look for the other.  ")
    session.refresh_from_db()
    assert session.cancelled
    assert session.cancel_reason == "I made two. Look for the other."


def test_cancel_without_reason_works(club, game_master, session, login):
    _cancel(login(game_master), club, session, "")
    session.refresh_from_db()
    assert session.cancelled
    assert session.cancel_reason == ""


def test_cancel_with_long_reason_is_refused(club, game_master, session, login):
    _cancel(login(game_master), club, session, "x" * 301)
    session.refresh_from_db()
    assert not session.cancelled


def test_edit_reason_on_cancelled_session(club, club_admin, session, login):
    _cancel(login(club_admin), club, session, "first")
    login(club_admin).post(_url("session_cancel_reason", club, session), {"reason": "second"})
    session.refresh_from_db()
    assert session.cancelled
    assert session.cancel_reason == "second"


def test_edit_reason_on_open_session_is_refused(club, game_master, session, login):
    login(game_master).post(_url("session_cancel_reason", club, session), {"reason": "no"})
    session.refresh_from_db()
    assert not session.cancelled
    assert session.cancel_reason == ""


def test_player_cannot_cancel_or_edit_reason(club, player, session, login):
    client = login(player)
    assert _cancel(client, club, session, "x").status_code == 403
    resp = client.post(_url("session_cancel_reason", club, session), {"reason": "x"})
    assert resp.status_code == 403
    session.refresh_from_db()
    assert not session.cancelled


def test_detail_page_shows_reason_escaped(club, player, game_master, session, login):
    _cancel(login(game_master), club, session, "<script>alert(1)</script>")
    html = login(player).get(_url("session_detail", club, session)).content.decode()
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert "<script>alert(1)</script>" not in html


def test_calendar_list_shows_reason(club, player, game_master, session, login):
    _cancel(login(game_master), club, session, "Look for the other <b>one</b>")
    html = login(player).get(reverse("play_sessions:calendar", args=[club.slug])).content.decode()
    assert "Look for the other &lt;b&gt;one&lt;/b&gt;" in html


def test_ics_summary_description_and_status(club):
    club.timezone = "UTC"
    club.save()
    PlaySession.objects.create(
        club=club,
        title="June Library D&D",
        starts_at=timezone.datetime(2024, 6, 15, 22, 0, tzinfo=UTC),
        cancelled=True,
        cancel_reason="Look for the other.",
        notes="Bring dice.",
    )
    ics = build_ics(club, timezone.datetime(2024, 6, 20, 12, 0, tzinfo=UTC))
    assert "SUMMARY:Cancelled: June Library D&D" in ics
    assert "DESCRIPTION:Look for the other.\\nBring dice." in ics
    assert "STATUS:CANCELLED" in ics
