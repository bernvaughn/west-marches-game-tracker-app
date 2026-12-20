"""Tests for the resume-setup row of the ready card (story U812)."""

import pytest
from django.urls import reverse

from accounts.dashboard_ready import todo_count
from accounts.tests.test_dashboard_ready import _membership, _provider_request, _ready_result
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("U812")]

SETUP_KEYS = {
    "info_identity",
    "info_stats",
    "info_abilities",
    "info_description",
    "level_choices",
    "hit_points",
    "spells",
    "starting_equipment",
    "magic_starting_items",
}


def _rows(club, player, character):
    return _ready_result(club, player, character)["rows"]


@pytest.fixture
def in_setup(character):
    character.setup_open = True
    character.save(update_fields=["setup_open"])
    return character


def test_one_setup_row_replaces_the_step_rows(club, player, in_setup):
    rows = _rows(club, player, in_setup)
    keys = [r["key"] for r in rows]
    assert keys.count("setup") == 1
    assert not SETUP_KEYS & set(keys)
    row = next(r for r in rows if r["key"] == "setup")
    assert row["label"] == "Finish setting up Aria"
    assert row["detail"].endswith("left")
    expected = reverse("characters:setup_next", kwargs={"club_slug": club.slug, "pk": in_setup.pk})
    assert row["url"] == expected
    assert row["done"] is False


def test_closed_setup_has_no_setup_row(club, player, character):
    keys = {r["key"] for r in _rows(club, player, character)}
    assert "setup" not in keys
    assert "info_identity" in keys


def test_the_setup_row_counts_as_one_todo(club, player, in_setup):
    request = _provider_request(club, player)
    membership = _membership(player, club)
    others = [r for r in _rows(club, player, in_setup) if r["key"] != "setup"]
    expected = 1 + sum(1 for r in others if not r["done"])
    assert todo_count(request, club, in_setup, membership) == expected


def test_other_members_character_gets_no_setup_row(club, player, other_player, in_setup):
    keys = {r["key"] for r in _ready_result(club, other_player, in_setup)["rows"]}
    assert "setup" not in keys


def test_setup_row_reads_ready_to_play_when_nothing_is_left(club, player, in_setup, monkeypatch):
    from player_characters import setup

    monkeypatch.setattr(
        setup,
        "progress",
        lambda character, key=None, build=None: setup.Progress(None, 3, 3, 0, None),
    )
    row = next(r for r in _rows(club, player, in_setup) if r["key"] == "setup")
    assert row["detail"] == "Ready to play"


def test_build_loads_once_in_setup(club, player, in_setup, monkeypatch):
    from accounts import dashboard_ready

    calls = []
    real = dashboard_ready.load_build
    monkeypatch.setattr(dashboard_ready, "load_build", lambda c: calls.append(c) or real(c))
    _rows(club, player, in_setup)
    assert len(calls) == 1
    assert isinstance(in_setup, Character)
