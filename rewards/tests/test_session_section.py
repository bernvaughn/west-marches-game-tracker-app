from datetime import timedelta

import pytest
from django.db import connection
from django.test import override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from play_sessions.models import SessionAttendance
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("U704")]


def _url(club, session):
    return reverse(
        "play_sessions:session_detail", kwargs={"club_slug": club.slug, "pk": session.pk}
    )


@pytest.fixture(autouse=True)
def tracked():
    with override_settings(SESSION_REWARDS_START=timezone.now() - timedelta(days=30)):
        yield


def _page(login, user, club, session):
    response = login(user).get(_url(club, session))
    assert response.status_code == 200
    return response.content.decode()


def test_gm_and_admin_see_section(login, club, played_session, game_master, club_admin):
    for user in (game_master, club_admin):
        html = _page(login, user, club, played_session)
        assert "Rewards" in html
        assert "Aria" in html
        assert "Loot: Open" in html
        assert "XP: Open" in html


def test_player_does_not_see_section(login, club, played_session, player):
    assert 'id="section-rewards"' not in _page(login, player, club, played_session)


def test_hidden_when_cancelled_future_or_no_played(login, club, game_master, played_session):
    played_session.cancelled = True
    played_session.save()
    assert 'id="section-rewards"' not in _page(login, game_master, club, played_session)
    played_session.cancelled = False
    played_session.starts_at = timezone.now() + timedelta(days=1)
    played_session.save()
    assert 'id="section-rewards"' not in _page(login, game_master, club, played_session)
    played_session.starts_at = timezone.now() - timedelta(days=1)
    played_session.save()
    played_session.attendance.update(played=False)
    assert 'id="section-rewards"' not in _page(login, game_master, club, played_session)


def test_requested_chip_links_to_grant(login, club, played_session, game_master, reward_request):
    html = _page(login, game_master, club, played_session)
    url = reverse("rewards:grant", args=[club.slug, reward_request.pk])
    assert f'href="{url}"' in html
    assert "Loot: Requested" in html


def test_declined_shows_note(login, club, played_session, game_master, declined_request):
    html = _page(login, game_master, club, played_session)
    assert "Loot: Nothing to record" in html
    assert "The table kept that one." in html


def test_points_hidden_when_downtime_off(
    login, club, played_session, game_master, club_features_off
):
    assert "Points: Open" in _page(login, game_master, club, played_session)
    club_features_off(club, "downtime")
    assert "Points:" not in _page(login, game_master, club, played_session)


def test_query_count_is_fixed(
    login, club, played_session, game_master, character, make_reward_request, declined_request
):
    from rewards import hooks_session

    class Req:
        pass

    req = Req()
    req.user = game_master
    req.club = club

    def count():
        with CaptureQueriesContext(connection) as ctx:
            hooks_session._context_fn(req, played_session)
        return len(ctx)

    count()
    one = count()
    for i in range(2):
        other = Character.objects.create(club=club, owner=character.owner, name=f"Extra {i}")
        SessionAttendance.objects.create(session=played_session, character=other, played=True)
        if i == 0:
            make_reward_request(other, played_session, ask_loot=True)
    assert count() == one
