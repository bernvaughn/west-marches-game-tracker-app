from datetime import timedelta

import pytest
from django.test import RequestFactory
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from downtime.views.play import _earn_hint
from play_sessions.models import PlayerRSVP, PlaySession, SessionSettings
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("U920")]

SHORT = "Not enough downtime points."


def _session(club, title="Friday game", hours=48, **extra):
    return PlaySession.objects.create(
        club=club, title=title, starts_at=timezone.now() + timedelta(hours=hours), **extra
    )


def _page(login, user, club, **headers):
    return login(user).get(reverse("downtime:play", args=[club.slug]), **headers).content.decode()


def test_unanswered_next_session_shows_line(login, club, player, character):
    s = _session(club)
    body = _page(login, player, club)
    assert "Earn 1 downtime point: answer the RSVP for" in body
    assert "Friday game" in body
    assert reverse("play_sessions:session_detail", args=[club.slug, s.pk]) in body


def test_amount_comes_from_club_setting(login, club, player, character):
    _session(club)
    SessionSettings.objects.update_or_create(club=club, defaults={"rsvp_points": 3})
    assert "Earn 3 downtime points:" in _page(login, player, club)


def test_same_start_uses_lower_id(login, club, player, character):
    start = timezone.now() + timedelta(hours=48)
    a = PlaySession.objects.create(club=club, title="Alpha", starts_at=start)
    b = PlaySession.objects.create(club=club, title="Bravo", starts_at=start)
    body = _page(login, player, club)
    assert reverse("play_sessions:session_detail", args=[club.slug, a.pk]) in body
    assert reverse("play_sessions:session_detail", args=[club.slug, b.pk]) not in body


def test_no_session_ahead(login, club, player, character):
    body = _page(login, player, club)
    assert "when you answer the RSVP for the next session." in body
    assert "No session is open for answers now." in body


def test_running_session_means_none_open(login, club, player, character):
    PlaySession.objects.create(
        club=club,
        title="Now",
        starts_at=timezone.now() - timedelta(hours=1),
        ends_at=timezone.now() + timedelta(hours=1),
    )
    _session(club, "Later")
    assert "No session is open for answers now." in _page(login, player, club)


def test_no_line_when_award_is_zero(login, club, player, character):
    _session(club)
    SessionSettings.objects.update_or_create(club=club, defaults={"rsvp_points": 0})
    assert "answer the RSVP" not in _page(login, player, club)


def test_no_line_when_sessions_off(login, club, player, character, club_features_off):
    _session(club)
    club_features_off(club, "sessions")
    assert "answer the RSVP" not in _page(login, player, club)


def test_no_line_when_answered(login, club, player, character):
    s = _session(club)
    member = Membership.objects.get(user=player, club=club)
    PlayerRSVP.objects.create(session=s, member=member, answer="yes")
    assert "answer the RSVP" not in _page(login, player, club)


def test_other_members_rsvp_does_not_hide_line(login, club, player, character, other_player):
    s = _session(club)
    other = Membership.objects.get(user=other_player, club=club)
    PlayerRSVP.objects.create(session=s, member=other, answer="yes")
    assert "answer the RSVP for" in _page(login, player, club)


def test_helper_none_when_downtime_off(club, player, character, club_features_off):
    _session(club)
    club_features_off(club, "downtime")
    request = RequestFactory().get("/")
    request.club = club
    request.membership = Membership.objects.get(user=player, club=club)
    assert _earn_hint(request, character) is None


def test_request_points_link_for_player_who_is_short(
    login, club, player, character, action, entries
):
    body = _page(login, player, club)
    assert SHORT in body
    assert "Request points" in body
    assert reverse("downtime:request_new", args=[club.slug]) in body


def test_no_request_link_with_enough_points(login, club, player, character, action, entries):
    from downtime import services

    services.award(character, 2)
    assert "Request points" not in _page(login, player, club)


@pytest.mark.parametrize("who", ["game_master", "club_admin"])
def test_no_request_link_for_gm_or_admin(login, club, action, entries, request, who):
    user = request.getfixturevalue(who)
    owner = Membership.objects.get(user=user, club=club)
    Character.objects.create(club=club, owner=owner, name="Hero")
    body = _page(login, user, club)
    assert SHORT in body
    assert "Request points" not in body


def test_htmx_jobs_partial_keeps_request_link(login, club, player, character, action, entries):
    body = _page(login, player, club, HTTP_HX_REQUEST="true")
    assert "Request points" in body
