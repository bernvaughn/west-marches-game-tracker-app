"""A93: agents read and propose effects."""

import pytest

from accounts.models import Membership, User
from agent_access.change_kinds import ChangeInvalid
from agent_access.change_kinds import get as get_kind
from agent_access.field_help import field_help
from agent_access.models import ProposedChange
from agent_access.services import changes
from agent_access.tokens import create_token
from character_build.models import CharacterChoice
from character_build.tests import effect_factories as factories
from character_options.models import (
    CharacterClass,
    Feat,
    FeatureOption,
    OptionFeature,
    Subclass,
)

pytestmark = [pytest.mark.django_db, pytest.mark.story("A93")]

TOUGH = [{"target": "max_hp", "amount": "per_level", "value": 2}]
ASI = [
    {
        "target": "ability",
        "key": "choice",
        "choose": {"count": 2, "from": [], "same_max": 2},
        "amount": "fixed",
        "value": 1,
        "cap": 20,
    }
]
DEFENSE = [{"target": "ac", "amount": "fixed", "value": 1, "condition": "armor"}]


@pytest.fixture
def admin_token(club):
    user = User.objects.create_user("agent-admin@example.com", password="pw", display_name="AA")
    Membership.objects.create(user=user, club=club, is_game_master=True, is_club_admin=True)
    return create_token(user, club, "Admin agent")


@pytest.fixture
def conn(admin_token):
    return admin_token[0]


@pytest.fixture
def secret(admin_token):
    return admin_token[1]


@pytest.fixture
def fighter(club):
    return CharacterClass.objects.create(club=club, name="Fighter")


@pytest.fixture
def style(club, fighter):
    feature = OptionFeature.objects.create(
        club=club,
        character_class=fighter,
        name="Style",
        choice_kind="option",
        choice_count=1,
    )
    FeatureOption.objects.create(
        feature=feature, name="Defense", effects=[{"id": "e1", **DEFENSE[0]}]
    )
    FeatureOption.objects.create(feature=feature, name="Dueling")
    return feature


def _data(res):
    return res["structuredContent"]


def _errors(club, kind, raw):
    with pytest.raises(ChangeInvalid) as exc:
        get_kind(kind).validate(club, raw)
    return exc.value.errors


def _approved(conn, kind, raw):
    change, _ = changes.propose(conn, kind, raw)
    return changes.approve(change, conn.user)


def _rows(change):
    return {r.label: r for r in get_kind(change.kind).diff(change)}


def test_lists_return_effects(call, secret, club, style):
    factories.tough(club)
    err, res = call(secret, "list_feats")
    assert not err
    assert _data(res)["feats"][0]["effects"][0]["target"] == "max_hp"
    err, res = call(secret, "list_option_features")
    row = _data(res)["features"][0]
    assert row["effects"] == []
    assert row["options"][0]["effects"][0]["condition"] == "armor"
    assert row["options"][1]["effects"] == []


def test_propose_feat_stores_normalized_effects(club, conn):
    change = _approved(conn, "feat_create", {"name": "Tough", "effects": TOUGH})
    feat = Feat.objects.get(pk=change.applied["feat_id"])
    assert feat.effects[0]["id"] == "e1"
    assert _rows(change)["Effects"].after == "Max HP +2 per level"


def test_bad_effects_are_refused(club, fighter, conn):
    bad = [{"target": "nope"}]
    assert "effects" in _errors(club, "feat_create", {"name": "A", "effects": bad})
    zero = [{"target": "max_hp", "amount": "fixed", "value": 0}]
    assert "effects" in _errors(club, "feat_create", {"name": "A", "effects": zero})
    many = [{"target": "max_hp", "amount": "fixed", "value": 1}] * 9
    assert "effects" in _errors(club, "feat_create", {"name": "A", "effects": many})
    errors = _errors(
        club,
        "option_feature_create",
        {
            "source_type": "classes",
            "source_id": fighter.pk,
            "name": "Skilled",
            "choice_kind": "skill",
            "choice_count": 1,
            "effects": ASI,
        },
    )
    assert "effects" in errors


def test_feat_update_diff_undo_and_keep(club, conn):
    feat = Feat.objects.create(club=club, name="Plain")
    change = _approved(conn, "feat_update", {"feat_id": feat.pk, "effects": ASI})
    row = _rows(change)["Effects"]
    assert row.before == "None"
    assert "ability" in row.after.lower() or "+1" in row.after
    feat.refresh_from_db()
    assert feat.effects[0]["id"] == "e1"
    other = _approved(conn, "feat_update", {"feat_id": feat.pk, "description": "Text"})
    assert "Effects" not in _rows(other)
    feat.refresh_from_db()
    assert feat.effects
    changes.undo(other, conn.user)
    changes.undo(change, conn.user)
    feat.refresh_from_db()
    assert feat.effects == []


def test_option_effects_apply_keep_and_clear(club, fighter, conn, style):
    change = _approved(
        conn,
        "option_feature_create",
        {
            "source_type": "classes",
            "source_id": fighter.pk,
            "name": "Style 2",
            "choice_kind": "option",
            "choice_count": 1,
            "options": [{"name": "Defense", "description": "", "effects": DEFENSE}],
            "effects": TOUGH,
        },
    )
    feature = OptionFeature.objects.get(pk=change.applied["feature_id"])
    assert feature.effects[0]["id"] == "e1"
    assert feature.options.get().effects[0]["condition"] == "armor"
    assert "Defense: AC +1 while wearing armor" in _rows(change)["Option effects"].after
    keep = _approved(
        conn,
        "option_feature_update",
        {"feature_id": style.pk, "options": [{"name": "Defense"}, {"name": "Dueling"}]},
    )
    assert style.options.get(name="Defense").effects
    assert "Option effects" not in _rows(keep)
    clear = _approved(
        conn,
        "option_feature_update",
        {"feature_id": style.pk, "options": [{"name": "Defense", "effects": []}]},
    )
    assert style.options.get(name="Defense").effects == []
    assert _rows(clear)["Option effects"].before.startswith("Defense: AC +1")
    changes.undo(clear, conn.user)
    assert style.options.get(name="Defense").effects


def test_pending_update_stored_before_option_effects_still_applies(club, conn, style):
    change, _ = changes.propose(
        conn,
        "option_feature_update",
        {"feature_id": style.pk, "description": "New text"},
    )
    before = dict(change.before)
    before["options"] = [{k: v for k, v in o.items() if k != "effects"} for o in before["options"]]
    change.before = before
    change.save()
    changes.approve(change, conn.user)
    style.refresh_from_db()
    assert style.description == "New text"


def test_bundle_carries_effects_and_refuses_bad_child(call, secret, club):
    err, res = call(
        secret,
        "propose_bundle",
        name="Feats",
        feats=[{"kind": "feat_create", "name": "Tough", "effects": TOUGH}],
    )
    assert not err
    pending = ProposedChange.objects.filter(kind="feat_create").first()
    assert pending.payload["effects"][0]["id"] == "e1"
    err, res = call(
        secret,
        "propose_bundle",
        name="Bad",
        feats=[{"kind": "feat_create", "name": "Odd", "effects": [{"target": "nope"}]}],
    )
    assert err
    assert "Effect 1" in res["content"][0]["text"]


def test_subclass_nested_feature_keeps_option_effects(club, fighter, conn):
    change = _approved(
        conn,
        "subclass_create",
        {
            "class_id": fighter.pk,
            "name": "Guardian",
            "features": [
                {
                    "name": "Stance",
                    "level": 3,
                    "choice_kind": "option",
                    "choice_count": 1,
                    "options": [{"name": "Shield", "description": "", "effects": DEFENSE}],
                }
            ],
        },
    )
    sub = Subclass.objects.get(pk=change.applied["subclass_id"])
    option = FeatureOption.objects.get(feature__subclass=sub)
    assert option.effects[0]["target"] == "ac"


@pytest.fixture
def hero(club, character, fighter):
    slot = OptionFeature.objects.create(
        club=club, character_class=fighter, name="Feat slot", choice_kind="feat", choice_count=1
    )
    character.class_option = fighter
    character.level = 3
    character.max_hp = 20
    character.save()
    character.slot_feature = slot
    return character


@pytest.mark.story("U1773")
def test_agent_proposes_half_proficiency_and_reads_the_source(call, secret, conn, hero):
    effect = {"target": "skill", "key": "all", "amount": "half_proficiency"}
    hero.wisdom = 12
    hero.save()
    name = "Jack of All Trades"
    change = _approved(conn, "feat_create", {"name": name, "effects": [effect]})
    CharacterChoice.objects.create(
        character=hero, feature=hero.slot_feature, slot=0, feat_id=change.applied["feat_id"]
    )
    err, res = call(secret, "get_character", character_id=hero.pk)
    assert not err
    rows = _data(res)["build"]["sheet_numbers"]
    skills = [row for row in rows if row["target"] == "skill"]
    assert len(skills) == 18
    for row in skills:
        assert any(
            line["label"] == name and line["amount"] == 1 and line["counted"]
            for line in row["lines"]
        )


def test_get_character_numbers_parts_and_pending(call, secret, club, hero):
    tough = factories.tough(club)
    CharacterChoice.objects.create(
        character=hero, feature=hero.slot_feature, slot=0, feat=tough, pre_automation=False
    )
    err, res = call(secret, "get_character", character_id=hero.pk)
    assert not err
    build = _data(res)["build"]
    hp = next(n for n in build["sheet_numbers"] if n["target"] == "max_hp")
    assert hp["total"] == 26
    assert hp["lines"][0]["label"] == "Tough"
    assert hp["adjustment"] is None
    assert build["features"][0]["picks"][0]["parts"] == {}

    CharacterChoice.objects.filter(character=hero).delete()
    asi = factories.asi_feat(club)
    pick = CharacterChoice.objects.create(
        character=hero, feature=hero.slot_feature, slot=0, feat=asi, pre_automation=False
    )
    err, res = call(secret, "get_character", character_id=hero.pk)
    pending = _data(res)["build"]["pending_parts"]
    assert pending[0]["source_type"] == "feat"
    assert pending[0]["source_name"] == asi.name
    assert pending[0]["effect_ids"] == ["e1"]
    pick.parts = {"e1": ["strength", "strength"]}
    pick.save()
    err, res = call(secret, "get_character", character_id=hero.pk)
    build = _data(res)["build"]
    assert build["pending_parts"] == []
    assert build["features"][0]["picks"][0]["parts"] == {"e1": ["strength", "strength"]}


@pytest.mark.story("U821")
def test_describe_and_field_help(call, secret):
    err, res = call(secret, "describe_mcp", topic="character_build")
    assert not err
    text = str(res)
    assert "effects_rule" in text
    assert "per_level" in text
    assert "flat_base" in text
    assert "flat_base" in field_help("effects")


@pytest.mark.story("U1374")
def test_propose_feat_accepts_a_speed_effect(club, conn):
    speed = [{"target": "speed", "amount": "fixed", "value": 30}]
    change = _approved(conn, "feat_create", {"name": "Boon of Speed", "effects": speed})
    feat = Feat.objects.get(pk=change.applied["feat_id"])
    assert feat.effects[0]["target"] == "speed"
    far = [{"target": "speed", "amount": "fixed", "value": 121}]
    assert "effects" in _errors(club, "feat_create", {"name": "A", "effects": far})


@pytest.mark.story("U1374")
def test_effects_rule_describes_speed(call, secret):
    err, res = call(secret, "describe_mcp", topic="character_build")
    assert not err
    text = str(res).replace("\\", "")
    assert '{"target":"speed","amount":"level_table","condition":"no_armor_no_shield"}' in text
