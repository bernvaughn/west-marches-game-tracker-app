"""Agents propose weapon mastery and counts from a level table (A117)."""

import json

import pytest

from accounts.models import Membership, User
from agent_access.change_kinds import get as get_kind
from agent_access.models import ProposedChange
from agent_access.services import changes
from agent_access.tokens import create_token
from character_build.choices import record_pick
from character_options.models import CharacterClass, OptionFeature
from items.models import Item

pytestmark = [pytest.mark.django_db, pytest.mark.story("A117")]

TABLE = {"columns": ["Masteries"], "rows": [{"level": 1, "values": ["3"]}]}
MASTERY = {"choice_kind": "mastery", "choice_count_kind": "table", "choice_from": ["martial_melee"]}


@pytest.fixture
def admin_pair(club):
    user = User.objects.create_user("mastery-admin@example.com", display_name="Admin")
    Membership.objects.create(user=user, club=club, is_club_admin=True, is_game_master=True)
    return create_token(user, club, "Mastery agent")


@pytest.fixture
def fighter(club):
    return CharacterClass.objects.create(club=club, name="Fighter")


@pytest.mark.parametrize("update", [False, True], ids=["create", "update"])
def test_propose_table_mastery(call, admin_pair, fighter, update):
    if update:
        feature = OptionFeature.objects.create(
            club=fighter.club, character_class=fighter, name="Mastery"
        )
        tool = "propose_option_feature_update"
        args = {"feature_id": feature.pk}
    else:
        tool = "propose_option_feature"
        args = {"source_type": "classes", "source_id": fighter.pk, "name": "Mastery"}

    err, result = call(admin_pair[1], tool, **args, **MASTERY, level_table=TABLE)
    assert not err, result
    change = ProposedChange.objects.get()
    row = next(row for row in get_kind(change.kind).diff(change) if row.label == "Choice")
    assert row.after == "Pick weapon masteries from the level table (Martial melee)"
    approved = changes.approve(change, admin_pair[0].user)
    feature = OptionFeature.objects.get(pk=approved.applied["feature_id"])
    assert (feature.choice_kind, feature.choice_count_kind, feature.choice_count) == (
        "mastery",
        "table",
        0,
    )
    assert feature.choice_from == ["martial_melee"]
    assert feature.level_table == TABLE

    err, result = call(
        admin_pair[1],
        "propose_option_feature_update",
        feature_id=feature.pk,
        description="New text",
    )
    assert not err, result
    changes.approve(ProposedChange.objects.latest("pk"), admin_pair[0].user)
    feature.refresh_from_db()
    assert feature.description == "New text"
    assert feature.choice_count_kind == "table"


@pytest.mark.parametrize(
    ("count_kind", "message"),
    [
        ("table", "A table count needs at least one level table row."),
        ("other", "Unknown choice count kind."),
    ],
)
def test_invalid_table_count_is_refused(call, admin_pair, fighter, count_kind, message):
    err, result = call(
        admin_pair[1],
        "propose_option_feature",
        source_type="classes",
        source_id=fighter.pk,
        name="Mastery",
        **{**MASTERY, "choice_count_kind": count_kind},
    )
    assert err
    assert message in str(result)
    assert not ProposedChange.objects.exists()


def test_read_table_count_and_weapon_pick(call, admin_pair, fighter, character):
    feature = OptionFeature.objects.create(
        club=fighter.club, character_class=fighter, name="Mastery", level_table=TABLE, **MASTERY
    )
    character.class_option = fighter
    character.level = 1
    character.save()
    weapon = Item.objects.create(
        club=fighter.club, name="Longsword", weapon_category="martial_melee", mastery="sap"
    )
    record_pick(character, feature, 0, weapon, "", None)

    err, result = call(
        admin_pair[1], "list_option_features", source_type="classes", source_id=fighter.pk
    )
    assert not err, result
    (row,) = result["structuredContent"]["features"]
    assert row["choice_kind"] == "mastery"
    assert row["choice_count_kind"] == "table"

    err, result = call(admin_pair[1], "get_character", character_id=character.pk)
    assert not err, result
    build = result["structuredContent"]["build"]
    row = next(row for row in build["features"] if row["feature_id"] == feature.pk)
    (pick,) = row["picks"]
    assert pick["value"] == weapon.pk
    assert pick["value_text"] == "Longsword (Sap)"


def test_describe_mastery_and_table_count(call, admin_pair):
    err, result = call(admin_pair[1], "describe_mcp", topic="character_build")
    assert not err, result
    rule = json.loads(result["content"][0]["text"])["character_build_rule"]
    for text in (
        "mastery",
        "simple_melee",
        "simple_ranged",
        "martial_melee",
        "martial_ranged",
        "first level table column at the class level",
        "choice_count is 0",
    ):
        assert text in rule
