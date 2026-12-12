"""Tests for pets side-menu entries and sheet section (U277, U278, U287)."""

import pytest
from django.test import RequestFactory

from accounts import navigation
from player_characters import sheet_sections

pytestmark = [pytest.mark.django_db, pytest.mark.story("U278")]


def _make_request(user, club):
    request = RequestFactory().get(f"/c/{club.slug}/")
    request.user = user
    request.club = club
    request.membership = club.memberships.filter(user=user).first()
    return request


def _url_names(nav):
    return [link.url_name for links in nav.values() for link in links]


def test_corral_and_pets_show_for_player(club, player):
    """A player sees Corral and Pets in the side menu."""
    nav = navigation.entries_for(_make_request(player, club))
    assert "pets:corral" in _url_names(nav), "Corral missing for player"
    assert "pets:shared" in _url_names(nav), "Pets missing for player"


def test_manage_pets_only_for_gm_and_admin(club, player, game_master, club_admin):
    """Manage pets shows for GM and admin, not a player."""
    nav_player = navigation.entries_for(_make_request(player, club))
    assert "pets:manage" not in _url_names(nav_player)

    for user in (game_master, club_admin):
        nav = navigation.entries_for(_make_request(user, club))
        assert "pets:manage" in _url_names(nav), f"Manage pets missing for {user}"


def test_nav_entries_hidden_when_pets_off(club, player, game_master, club_features_off):
    """None of the pets entries show when the feature is off."""
    club_features_off(club, "pets")
    for user in (player, game_master):
        nav = navigation.entries_for(_make_request(user, club))
        names = _url_names(nav)
        assert "pets:corral" not in names
        assert "pets:shared" not in names
        assert "pets:manage" not in names


def test_pets_sheet_section_registered_and_restored():
    """The pets sheet section is registered and survives clear + restore defaults."""
    sheet_sections._clear_sections()
    sheet_sections.restore_app_defaults()
    assert "pets" in sheet_sections._sections


def test_pets_sheet_section_returns_no_section(club, player, character):
    """get_sheet_sections returns no pets section (stub context returns None)."""
    from accounts.models import Membership

    owner = Membership.objects.get(user=player, club=club)
    request = RequestFactory().get(f"/c/{club.slug}/")
    request.user = player
    request.club = club
    sections = sheet_sections.get_sheet_sections(request, character)
    assert all(section["key"] != "pets" for section in sections)
