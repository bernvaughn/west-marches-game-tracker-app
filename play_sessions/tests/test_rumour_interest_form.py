from datetime import timedelta
from unittest import mock

import pytest
from django.urls import NoReverseMatch, reverse
from django.utils import timezone

from accounts.models import Membership
from map.models import HexMap, Location, Tile
from play_sessions.models import PlaySession, Rumour, RumourInterest
from play_sessions.views import schedule
from quests.models import Quest

pytestmark = [pytest.mark.django_db, pytest.mark.story("U523")]


def _mem(user, club):
    return Membership.objects.get(user=user, club=club)


def _rumour(club, text, **kw):
    return Rumour.objects.create(club=club, text=text, **kw)


def _session(club):
    return PlaySession.objects.create(
        club=club, title="S", starts_at=timezone.now() + timedelta(days=3)
    )


def _urls(club, gm):
    s = _session(club)
    return [
        reverse("play_sessions:session_create", args=[club.slug]),
        reverse("play_sessions:session_edit", args=[club.slug, s.pk]),
    ]


def test_card_shows_details_on_both_pages(club, game_master, player, login):
    hex_map = HexMap.objects.create(club=club, name="M")
    tile = Tile.objects.filter(map=hex_map).first() or Tile.objects.create(map=hex_map, q=0, r=0)
    loc = Location.objects.create(tile=tile, name="Old Tower")
    quest = Quest.objects.create(club=club, name="Lost Crown")
    r = _rumour(club, "Lights in the tower", location=loc, quest=quest)
    RumourInterest.objects.create(rumour=r, membership=_mem(player, club))
    client = login(game_master)
    for url in _urls(club, game_master):
        html = client.get(url).content.decode()
        assert "What players want" in html
        assert "Lights in the tower" in html
        assert "Old Tower" in html
        assert "Lost Crown" in html
        assert "1 want to go" not in html
        assert "1 wants to go" in html
        assert "Player" in html


def test_sort_by_count_then_newest(club, game_master, player, other_player, login):
    old = _rumour(club, "old")
    new = _rumour(club, "new")
    popular = _rumour(club, "popular")
    for u in (player, other_player):
        RumourInterest.objects.create(rumour=popular, membership=_mem(u, club))
    Rumour.objects.filter(pk=old.pk).update(created=timezone.now() - timedelta(days=1))
    url = reverse("play_sessions:session_create", args=[club.slug])
    got = login(game_master).get(url).context["rumours"]
    assert [r.text for r in got] == ["popular", "new", "old"]
    assert got[0].interest_count == 2
    assert new.pk == got[1].pk


@pytest.mark.parametrize("n", [1, 4])
def test_two_queries_whatever_the_rumour_count(club, player, django_assert_num_queries, n):
    for i in range(n):
        r = _rumour(club, f"r{i}")
        RumourInterest.objects.create(rumour=r, membership=_mem(player, club))
    with django_assert_num_queries(2):
        rumours = schedule._rumour_interest(club)
        for r in rumours:
            names = [str(i.membership.user) for i in r.current_interests]
            assert names
            assert r.location is None
            assert r.quest is None


def test_other_club_rumours_never_show(club, other_club, game_master, login):
    _rumour(other_club, "secret elsewhere")
    for url in _urls(club, game_master):
        resp = login(game_master).get(url)
        assert resp.context["rumours"] == []
        assert "secret elsewhere" not in resp.content.decode()


def test_closed_and_deactivated_do_not_show_or_count(club, game_master, player, login):
    _rumour(club, "closed one", closed=True)
    r = _rumour(club, "open one")
    RumourInterest.objects.create(rumour=r, membership=_mem(player, club))
    Membership.objects.filter(user=player, club=club).update(deactivated_at=timezone.now())
    url = reverse("play_sessions:session_create", args=[club.slug])
    resp = login(game_master).get(url)
    html = resp.content.decode()
    assert "closed one" not in html
    assert resp.context["rumours"][0].interest_count == 0
    assert "Nobody yet" in html


def test_empty_state_and_board_link(club, game_master, login):
    url = reverse("play_sessions:session_create", args=[club.slug])
    client = login(game_master)
    orig = reverse

    def fake_missing(name, *a, **k):
        if name == "play_sessions:rumours":
            raise NoReverseMatch
        return orig(name, *a, **k)

    with mock.patch.object(schedule, "reverse", side_effect=fake_missing):
        html = client.get(url).content.decode()
    assert "No rumours yet." in html
    assert "Open the rumour board" not in html

    def fake_with(name, *a, **k):
        if name == "play_sessions:rumours":
            return "/board/"
        return orig(name, *a, **k)

    with mock.patch.object(schedule, "reverse", side_effect=fake_with):
        html = client.get(url).content.decode()
    assert 'href="/board/"' in html


def test_player_cannot_reach_pages(club, game_master, player, login):
    _rumour(club, "hidden hook")
    for url in _urls(club, game_master):
        resp = login(player).get(url)
        assert resp.status_code in (302, 403)
        assert "hidden hook" not in resp.content.decode()
