"""A103: agents read hit dice and hit points, and propose a class's hit die."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from accounts.models import Membership, User
from agent_access.change_kinds import ChangeInvalid
from agent_access.change_kinds import get as get_kind
from agent_access.mcp.server import server  # noqa: F401
from agent_access.mcp.tools_character_build import build_block
from agent_access.models import ProposedChange
from agent_access.services import changes
from agent_access.tokens import create_token
from character_build.models import HitPointRule
from character_build.tests.hp_factories import (
    fighter_wizard,
    hand_fighter,
    hp_row,
    new_fighter,
)
from character_options.models import CharacterClass, Species
from player_characters.classes import prefetch_classes
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("A103")]


@pytest.fixture
def admin_connection(club):
    user = User.objects.create_user("a103-admin@example.com", password="pw", display_name="A")
    Membership.objects.create(user=user, club=club, is_game_master=True, is_club_admin=True)
    return create_token(user, club, "Admin agent")[0], user


def _propose(connection_pair, kind_key, raw):
    change, _ = changes.propose(connection_pair[0], kind_key, raw)
    return change


def _errors(club, kind_key, raw):
    with pytest.raises(ChangeInvalid) as exc:
        get_kind(kind_key).validate(club, raw)
    return exc.value.errors


def _data(mcp, secret, tool, **args):
    status, result = mcp(secret, tool, **args)
    assert status == 200 and not result.get("isError"), result
    return result["structuredContent"]


def test_list_class_rows_carry_hit_die(mcp, gm_connection, club):
    CharacterClass.objects.create(club=club, name="Fighter", hit_die=10)
    CharacterClass.objects.create(club=club, name="Mystic")
    Species.objects.create(club=club, name="Elf")
    data = _data(mcp, gm_connection[1], "list_character_options")
    rows = {o["name"]: o for o in data["options"]}
    assert rows["Fighter"]["hit_die"] == 10
    assert rows["Mystic"]["hit_die"] is None
    assert "hit_die" not in rows["Elf"]


def test_create_class_with_hit_die_apply_and_undo(admin_connection, club):
    admin = admin_connection[1]
    change = _propose(
        admin_connection,
        "character_option_create",
        {"option_type": "classes", "name": "Bard", "hit_die": 8},
    )
    rows = {r.label: r for r in get_kind("character_option_create").diff(change)}
    assert rows["Hit die"].after == "d8"
    changes.approve(change, admin)
    assert CharacterClass.objects.get(club=club, name="Bard").hit_die == 8
    changes.undo(change, admin)
    assert not CharacterClass.objects.filter(club=club, name="Bard").exists()


def test_update_hit_die_change_clear_and_undo(admin_connection, club):
    admin = admin_connection[1]
    option = CharacterClass.objects.create(club=club, name="Bard", hit_die=8)
    change = _propose(
        admin_connection,
        "character_option_update",
        {"option_type": "classes", "option_id": option.pk, "hit_die": 12},
    )
    rows = {r.label: r for r in get_kind("character_option_update").diff(change)}
    assert (rows["Hit die"].before, rows["Hit die"].after) == ("d8", "d12")
    changes.approve(change, admin)
    option.refresh_from_db()
    assert option.hit_die == 12
    changes.undo(change, admin)
    option.refresh_from_db()
    assert option.hit_die == 8

    clear = _propose(
        admin_connection,
        "character_option_update",
        {"option_type": "classes", "option_id": option.pk, "hit_die": ""},
    )
    changes.approve(clear, admin)
    option.refresh_from_db()
    assert option.hit_die is None
    changes.undo(clear, admin)
    option.refresh_from_db()
    assert option.hit_die == 8


def test_stale_hit_die_refuses_apply(admin_connection, club):
    option = CharacterClass.objects.create(club=club, name="Bard", hit_die=8)
    change = _propose(
        admin_connection,
        "character_option_update",
        {"option_type": "classes", "option_id": option.pk, "hit_die": 12},
    )
    CharacterClass.objects.filter(pk=option.pk).update(hit_die=6)
    with pytest.raises(ChangeInvalid):
        changes.approve(change, admin_connection[1])
    change.refresh_from_db()
    option.refresh_from_db()
    assert change.status == ProposedChange.Status.PENDING
    assert option.hit_die == 6


@pytest.mark.parametrize("slug", ["species", "backgrounds"])
def test_other_types_refuse_hit_die(club, slug):
    errors = _errors(
        club, "character_option_create", {"option_type": slug, "name": "X", "hit_die": 8}
    )
    assert errors["hit_die"] == "Only a class has a hit die."


@pytest.mark.parametrize("value", [7, True, "big", 20])
def test_bad_hit_die_refused(club, value):
    errors = _errors(
        club, "character_option_create", {"option_type": "classes", "name": "X", "hit_die": value}
    )
    assert "hit_die" in errors


def test_species_update_with_hit_die_refused(club):
    option = Species.objects.create(club=club, name="Elf")
    errors = _errors(
        club,
        "character_option_update",
        {"option_type": "species", "option_id": option.pk, "hit_die": 8},
    )
    assert "hit_die" in errors


def _hp(mcp, gm_connection, character):
    data = _data(mcp, gm_connection[1], "get_character", character_id=character.pk)
    return data["build"]["hit_points"]


def test_hand_fighter(mcp, gm_connection, club, player):
    character = hand_fighter(club, Membership.objects.get(user=player, club=club))
    hp = _hp(mcp, gm_connection, character)
    assert hp["rule"] == "both"
    assert hp["hand_number"] is True
    assert hp["max_hp_entered"] == 28
    assert {lv["method"] for lv in hp["levels"]} == {"hand"}
    assert hp["pending_levels"] == []


def test_new_fighter_pending(mcp, gm_connection, club, player):
    character = new_fighter(club, Membership.objects.get(user=player, club=club))
    hp = _hp(mcp, gm_connection, character)
    assert hp["hand_number"] is False
    assert hp["max_hp_entered"] is None
    first = hp["levels"][0]
    assert (first["method"], first["value"], first["first_level"]) == ("first", 10, True)
    assert [p["class_level"] for p in hp["pending_levels"]] == [2, 3, 4, 5]
    assert hp["pending_levels"][0]["die"] == 10


def test_fighter_wizard_row_and_fixed_rule(mcp, gm_connection, club, player):
    character = fighter_wizard(club, Membership.objects.get(user=player, club=club))
    fighter = CharacterClass.objects.get(club=club, name="Fighter")
    hp_row(character, fighter, 2, "fixed", value=6)
    HitPointRule.objects.create(club=club, method="fixed")
    hp = _hp(mcp, gm_connection, character)
    assert hp["rule"] == "fixed"
    by_key = {(lv["class_name"], lv["class_level"]): lv for lv in hp["levels"]}
    assert by_key[("Fighter", 2)]["method"] == "fixed"
    assert by_key[("Fighter", 2)]["value"] == 6
    assert by_key[("Wizard", 1)]["pending"] is True
    assert by_key[("Wizard", 1)]["fixed_value"] == 4


def test_hit_points_adds_one_query(club, player):
    made = new_fighter(club, Membership.objects.get(user=player, club=club))
    character = prefetch_classes(Character.objects.filter(pk=made.pk)).get()
    build_block(character)
    with CaptureQueriesContext(connection) as with_all:
        build_block(character)
    from agent_access.mcp import tools_character_build as module

    original = module._hit_points
    module._hit_points = lambda c, s: {}
    try:
        with CaptureQueriesContext(connection) as without:
            build_block(character)
    finally:
        module._hit_points = original
    assert len(with_all) - len(without) <= 1
