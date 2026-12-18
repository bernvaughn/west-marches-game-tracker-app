"""A100: agents see initiative advantage and propose the advantage effect."""

import pytest

from accounts.models import Membership, User
from agent_access.change_kinds import ChangeInvalid
from agent_access.change_kinds import get as get_kind
from agent_access.services import changes
from agent_access.tokens import create_token
from character_build.models import CharacterChoice
from character_options.effects import normalize
from character_options.models import CharacterClass, Feat, OptionFeature

pytestmark = [pytest.mark.django_db, pytest.mark.story("A100")]

ADV = {"target": "initiative", "amount": "advantage", "value": 0}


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
def hero(club, character, fighter):
    slot = OptionFeature.objects.create(
        club=club, character_class=fighter, name="Feat slot", choice_kind="feat", choice_count=1
    )
    character.class_option = fighter
    character.level = 3
    character.dexterity = 14
    character.save()
    character.slot_feature = slot
    return character


def _errors(club, kind, raw):
    with pytest.raises(ChangeInvalid) as exc:
        get_kind(kind).validate(club, raw)
    return exc.value.errors


def _approved(conn, kind, raw):
    change, _ = changes.propose(conn, kind, raw)
    return changes.approve(change, conn.user)


def _rows(change):
    return {r.label: r for r in get_kind(change.kind).diff(change)}


def _initiative(call, secret, character):
    err, res = call(secret, "get_character", character_id=character.pk)
    assert not err
    return res["structuredContent"]["build"]["sheet_numbers"]


def test_feat_with_advantage_is_accepted_and_applies(conn):
    change = _approved(conn, "feat_create", {"name": "Quick", "effects": [ADV]})
    feat = Feat.objects.get(pk=change.applied["feat_id"])
    assert feat.effects[0]["id"] == "e1"
    assert feat.effects[0]["amount"] == "advantage"
    assert _rows(change)["Effects"].after == "Advantage on Initiative rolls"


def test_option_with_advantage_is_accepted(conn, fighter):
    change = _approved(
        conn,
        "option_feature_create",
        {
            "source_type": "classes",
            "source_id": fighter.pk,
            "name": "Stance",
            "choice_kind": "option",
            "choice_count": 1,
            "options": [{"name": "Quick", "description": "", "effects": [ADV]}],
        },
    )
    feature = OptionFeature.objects.get(pk=change.applied["feature_id"])
    assert feature.options.get().effects[0]["amount"] == "advantage"


def test_advantage_off_initiative_is_refused(club):
    off = {"target": "max_hp", "amount": "advantage", "value": 0}
    assert "effects" in _errors(club, "feat_create", {"name": "A", "effects": [off]})
    valued = {**ADV, "value": 1}
    assert "effects" in _errors(club, "feat_create", {"name": "A", "effects": [valued]})


def test_get_character_shows_initiative_advantage(call, secret, club, hero):
    feat = Feat.objects.create(club=club, name="Quick", effects=normalize([ADV]))
    CharacterChoice.objects.create(
        character=hero, feature=hero.slot_feature, slot=0, feat=feat, pre_automation=False
    )
    rows = _initiative(call, secret, hero)
    for row in rows:
        assert row["advantage"] is (row["target"] == "initiative")
        for line in row["lines"]:
            assert line["advantage"] is (row["target"] == "initiative")
    init = next(r for r in rows if r["target"] == "initiative")
    assert len(init["lines"]) == 1
    assert init["lines"][0]["amount"] is None
    assert init["lines"][0]["counted"] is True

    CharacterChoice.objects.filter(character=hero).delete()
    armor = Feat.objects.create(
        club=club, name="Armored", effects=normalize([{**ADV, "condition": "armor"}])
    )
    CharacterChoice.objects.create(
        character=hero, feature=hero.slot_feature, slot=0, feat=armor, pre_automation=False
    )
    init = next(r for r in _initiative(call, secret, hero) if r["target"] == "initiative")
    assert init["advantage"] is False
    assert init["lines"][0]["counted"] is False
    assert init["lines"][0]["advantage"] is False


def test_effects_rule_explains_advantage(call, secret):
    err, res = call(secret, "describe_mcp", topic="character_build")
    assert not err
    text = str(res)
    assert "initiative only" in text
    assert "10 + the worked Perception skill" in text
