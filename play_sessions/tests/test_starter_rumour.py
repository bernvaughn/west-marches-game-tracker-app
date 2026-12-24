"""Tests for the starter rumour (U1058)."""

import pytest
from django.urls import reverse

from accounts.starter_content import seed_starter_content
from play_sessions.models import Rumour
from play_sessions.starter import seed_starter_rumour

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1058")]

TEXT = "Lights were seen at the old watchtower. Nobody has lived there for years."


def _url(club, name, *args):
    return reverse(f"play_sessions:{name}", args=[club.slug, *args])


def test_seed_makes_one_unowned_rumour(club):
    rumour = seed_starter_rumour(club)
    assert Rumour.objects.get(club=club) == rumour
    assert rumour.text == TEXT
    assert rumour.is_starter
    assert rumour.created_by is None
    assert rumour.location is None
    assert rumour.quest is None


def test_seed_starter_content_adds_rumour_to_board(club, player, login):
    assert seed_starter_content(club)["rumour"] is not None
    resp = login(player).get(_url(club, "rumour_board"))
    assert resp.status_code == 200
    assert "old watchtower" in resp.content.decode()


def test_gm_sees_badge(club, game_master, login):
    seed_starter_rumour(club)
    html = login(game_master).get(_url(club, "rumour_board")).content.decode()
    assert "old watchtower" in html
    assert "Starter" in html


def test_player_sees_no_badge(club, player, login):
    seed_starter_rumour(club)
    html = login(player).get(_url(club, "rumour_board")).content.decode()
    assert "old watchtower" in html
    assert "Starter" not in html


def test_edit_clears_mark(club, game_master, login):
    rumour = seed_starter_rumour(club)
    resp = login(game_master).post(_url(club, "rumour_edit", rumour.pk), {"text": "New hook"})
    assert resp.status_code == 302
    rumour.refresh_from_db()
    assert not rumour.is_starter
    assert rumour.text == "New hook"


def test_failed_edit_keeps_mark(club, game_master, login):
    rumour = seed_starter_rumour(club)
    resp = login(game_master).post(_url(club, "rumour_edit", rumour.pk), {"text": ""})
    assert resp.status_code == 200
    rumour.refresh_from_db()
    assert rumour.is_starter


def test_htmx_interest_keeps_badge_for_gm_only(club, game_master, player, login):
    rumour = seed_starter_rumour(club)
    url = _url(club, "rumour_interest", rumour.pk)
    data = {"want": "1"}
    gm = login(game_master).post(url, data, HTTP_HX_REQUEST="true")
    assert "Starter" in gm.content.decode()
    pl = login(player).post(url, data, HTTP_HX_REQUEST="true")
    assert "old watchtower" in pl.content.decode()
    assert "Starter" not in pl.content.decode()
