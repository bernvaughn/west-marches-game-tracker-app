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
    "info_pronouns",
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
    optional = _ready_result(club, player, in_setup)["optional_rows"]
    assert "info_pronouns" not in {r["key"] for r in optional}
    row = next(r for r in rows if r["key"] == "setup")
    assert row["label"] == "Finish setting up Aria"
    assert "step" in row["detail"] and "left" in row["detail"]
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


COMPLETE = {
    "char_class": "Fighter",
    "species": "Human",
    "background": "Soldier",
    "level": 1,
    "max_hp": 10,
    "armor_class": 12,
    "strength": 10,
    "dexterity": 14,
    "constitution": 12,
    "intelligence": 13,
    "wisdom": 15,
    "charisma": 11,
}


def _info(club, player, character, **fields):
    fields = {**COMPLETE, "pronouns": "", "alignment": "", **fields}
    for name, value in fields.items():
        setattr(character, name, value)
    character.save(update_fields=list(fields))
    result = _ready_result(club, player, character)
    return result, {r["key"]: r for r in result["optional_rows"] + result["rows"]}


@pytest.mark.story("U2465")
@pytest.mark.parametrize("field", ["physical_description", "description"])
def test_described_character_gets_one_optional_row(club, player, character, field):
    result, by_key = _info(club, player, character, **{field: "Tall and scarred."})
    row = next(r for r in result["optional_rows"] if r["key"] == "info_pronouns")
    assert row["optional"] is True
    assert row["label"] == "Add pronouns and alignment"
    assert row["url"].endswith("#id_pronouns")
    full, _ = _info(
        club, player, character, pronouns="she/her", alignment="NG", **{field: "Tall and scarred."}
    )
    assert result["total"] == full["total"]
    assert "info_pronouns" not in {r["key"] for r in result["rows"]}


@pytest.mark.story("PRSTORY")
def test_no_description_gets_the_pronouns_row_only(club, player, character):
    _result, by_key = _info(club, player, character, description="", physical_description="")
    assert by_key["info_pronouns"]["optional"] is True
    assert "info_description" not in by_key


@pytest.mark.story("PRSTORY")
def test_two_counted_info_rows_do_not_hide_pronouns_row(club, player, character):
    result, by_key = _info(
        club, player, character, char_class="", species="", level=None, description=""
    )
    counted = [r["key"] for r in result["rows"] if r["key"].startswith("info_")]
    assert len(counted) == 2
    assert "info_pronouns" in by_key
    assert "info_pronouns" not in counted


@pytest.mark.story("U2465")
@pytest.mark.parametrize(
    ("fields", "label", "anchor"),
    [
        ({"alignment": "NG"}, "Add pronouns", "#id_pronouns"),
        ({"pronouns": "she/her"}, "Add alignment", "#id_alignment"),
    ],
)
def test_one_label_for_each_missing_field(club, player, character, fields, label, anchor):
    _result, by_key = _info(club, player, character, physical_description="Tall.", **fields)
    assert by_key["info_pronouns"]["label"] == label
    assert by_key["info_pronouns"]["url"].endswith(anchor)


@pytest.mark.story("U2465")
def test_complete_identity_has_no_row(club, player, character):
    _result, by_key = _info(
        club, player, character, physical_description="Tall.", pronouns="she/her", alignment="NG"
    )
    assert "info_pronouns" not in by_key


@pytest.mark.story("U2478")
def test_setup_row_uses_the_same_count_text_as_the_gear_page(club, player, in_setup):
    from player_characters import setup

    progress = setup.progress(in_setup)
    row = next(r for r in _rows(club, player, in_setup) if r["key"] == "setup")
    assert row["detail"] == progress.left_text.rstrip(".")
