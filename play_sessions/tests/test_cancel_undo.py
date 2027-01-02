"""U1460: cancel from Manage asks for confirmation and can be undone."""

from datetime import timedelta

import pytest
from bs4 import BeautifulSoup
from django.urls import reverse
from django.utils import timezone

from play_sessions.models import PlaySession
from play_sessions.services import cancel_session

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1460")]


@pytest.fixture
def session(club):
    return PlaySession.objects.create(
        club=club, title="June Library D&D", starts_at=timezone.now() + timedelta(days=3)
    )


def _url(name, club, session):
    return reverse(f"play_sessions:{name}", args=[club.slug, session.pk])


def _mark_played(session):
    from accounts.models import Membership
    from play_sessions.models import SessionAttendance
    from player_characters.models import Character

    owner = Membership.objects.filter(club=session.club).first()
    character = Character.objects.create(club=session.club, owner=owner, name="Aria")
    SessionAttendance.objects.create(session=session, character=character, played=True)


def test_confirm_page_shows_reason_box_and_does_not_cancel(club, game_master, session, login):
    resp = login(game_master).get(_url("session_cancel_confirm", club, session))
    assert resp.status_code == 200
    html = resp.content.decode()
    assert 'name="reason"' in html
    assert "Cancel the session" in html
    assert "Keep the session" in html
    session.refresh_from_db()
    assert not session.cancelled


def test_player_gets_403_on_confirm_and_uncancel(club, player, session, login):
    client = login(player)
    assert client.get(_url("session_cancel_confirm", club, session)).status_code == 403
    assert client.post(_url("session_uncancel", club, session)).status_code == 403


def test_confirm_redirects_when_cancelled(club, game_master, session, login):
    cancel_session(session)
    resp = login(game_master).get(_url("session_cancel_confirm", club, session))
    assert resp.status_code == 302
    assert resp.url == _url("session_detail", club, session)


def test_confirm_redirects_when_played(club, game_master, session, login):
    _mark_played(session)
    resp = login(game_master).get(_url("session_cancel_confirm", club, session))
    assert resp.status_code == 302


def test_detail_has_edit_in_header_and_one_cancel_link_in_manage(club, game_master, session, login):
    html = login(game_master).get(_url("session_detail", club, session)).content.decode()
    page = BeautifulSoup(html, "html.parser")
    edit = _url("session_edit", club, session)
    [edit_link] = page.find_all("a", href=edit)
    assert edit_link in page.select(".wm-page-header a.btn-outline-secondary")
    assert edit_link.get_text(strip=True) == "Edit session"

    confirm = _url("session_cancel_confirm", club, session)
    [cancel_link] = page.find_all("a", href=confirm)
    assert cancel_link in page.select("#section-manage a.btn-outline-danger")
    assert cancel_link.get_text(strip=True) == "Cancel session"
    assert f'action="{_url("session_cancel", club, session)}"' not in html


def test_detail_has_no_edit_or_cancel_link_for_player(club, player, session, login):
    html = login(player).get(_url("session_detail", club, session)).content.decode()
    assert _url("session_edit", club, session) not in html
    assert _url("session_cancel_confirm", club, session) not in html


def test_detail_has_no_cancel_link_when_cancelled_or_played(club, game_master, session, login):
    client = login(game_master)
    confirm = _url("session_cancel_confirm", club, session)
    _mark_played(session)
    assert confirm not in client.get(_url("session_detail", club, session)).content.decode()
    session.attendance.all().delete()
    cancel_session(session)
    assert confirm not in client.get(_url("session_detail", club, session)).content.decode()


def test_undo_puts_session_back_and_clears_reason(club, game_master, session, login):
    cancel_session(session, "Sick")
    resp = login(game_master).post(_url("session_uncancel", club, session))
    assert resp.status_code == 302
    session.refresh_from_db()
    assert not session.cancelled
    assert session.cancel_reason == ""


def test_undo_button_only_on_cancelled_unplayed_session(club, game_master, session, login):
    client = login(game_master)
    detail = _url("session_detail", club, session)
    assert "Undo cancel" not in client.get(detail).content.decode()
    cancel_session(session)
    assert "Undo cancel" in client.get(detail).content.decode()
    _mark_played(session)
    assert "Undo cancel" not in client.get(detail).content.decode()


def test_undo_refused_when_played(club, game_master, session, login):
    cancel_session(session)
    _mark_played(session)
    login(game_master).post(_url("session_uncancel", club, session))
    session.refresh_from_db()
    assert session.cancelled


def test_club_admin_can_undo(club, club_admin, session, login):
    cancel_session(session)
    login(club_admin).post(_url("session_uncancel", club, session))
    session.refresh_from_db()
    assert not session.cancelled
