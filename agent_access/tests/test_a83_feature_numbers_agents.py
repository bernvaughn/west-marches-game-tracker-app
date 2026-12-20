"""Agents read and propose a feature's uses, recharge and level table (A83)."""

import pytest

from accounts.models import Membership, User
from agent_access.change_kinds import ChangeInvalid
from agent_access.change_kinds import get as get_kind
from agent_access.models import ProposedChange
from agent_access.services import changes
from agent_access.tokens import create_token
from character_options.models import CharacterClass, OptionFeature

pytestmark = [pytest.mark.django_db, pytest.mark.story("A83")]

CREATE = "option_feature_create"
UPDATE = "option_feature_update"
TABLE = {
    "columns": ["Energy dice"],
    "rows": [{"level": 1, "values": ["2d8"]}, {"level": 5, "values": ["6d8"]}],
}
NUMBERS = {
    "uses_kind": "fixed",
    "uses_count": 3,
    "recharge": "long",
    "level_table": TABLE,
}
BLANK = {"uses_kind": "", "uses_count": 0, "uses_ability": "", "recharge": "", "level_table": {}}


@pytest.fixture
def admin_pair(club):
    user = User.objects.create_user("agent-admin@example.com", password="pw", display_name="AA")
    Membership.objects.create(user=user, club=club, is_game_master=True, is_club_admin=True)
    return create_token(user, club, "Admin agent")


@pytest.fixture
def admin_connection(admin_pair):
    return admin_pair[0]


@pytest.fixture
def fighter(club):
    return CharacterClass.objects.create(club=club, name="Fighter")


def _errors(club, kind, raw):
    with pytest.raises(ChangeInvalid) as exc:
        get_kind(kind).validate(club, raw)
    return exc.value.errors


def _create_raw(source, **extra):
    return {"source_type": "classes", "source_id": source.pk, "name": "Trait", **extra}


def _rows(change):
    return {r.label: (r.before, r.after) for r in get_kind(change.kind).diff(change)}


def test_create_shows_diff_applies_and_undoes(club, fighter, admin_connection):
    change, _ = changes.propose(admin_connection, CREATE, _create_raw(fighter, **NUMBERS))
    rows = _rows(change)
    assert rows["Uses"][1] == "3 uses, long rest"
    assert rows["Level table"][1] == "Energy dice: 2d8 at level 1, 6d8 at level 5"
    change = changes.approve(change, admin_connection.user)
    f = OptionFeature.objects.get(name="Trait")
    assert (f.uses_kind, f.uses_count, f.recharge) == ("fixed", 3, "long")
    assert f.level_table == TABLE
    assert change.applied["uses_count"] == 3
    changes.undo(change, admin_connection.user)
    assert not OptionFeature.objects.filter(name="Trait").exists()


def test_create_without_numbers_shows_none(club, fighter, admin_connection):
    change, _ = changes.propose(admin_connection, CREATE, _create_raw(fighter))
    rows = _rows(change)
    assert rows["Uses"][1] == "None"
    assert rows["Level table"][1] == "None"
    changes.approve(change, admin_connection.user)
    f = OptionFeature.objects.get(name="Trait")
    assert f.level_table == {} and f.uses_kind == ""


def test_bad_values_report_every_error_without_raising(club, fighter):
    errors = _errors(
        club,
        CREATE,
        _create_raw(
            fighter,
            name=" ",
            uses_kind=["fixed"],
            uses_count=0,
            recharge=5,
            level_table={"columns": ["", "A"], "rows": []},
        ),
    )
    assert {"name", "uses_kind", "recharge", "level_table"} <= set(errors)
    errors = _errors(club, CREATE, _create_raw(fighter, uses_kind="fixed", uses_count=0))
    assert "uses_count" in errors
    errors = _errors(club, CREATE, _create_raw(fighter, uses_count="3", level_table=[1]))
    assert {"uses_count", "level_table"} <= set(errors)


def test_update_diff_apply_and_undo(club, fighter, admin_connection):
    f = OptionFeature.objects.create(club=club, character_class=fighter, name="Surge")
    change, _ = changes.propose(admin_connection, UPDATE, {"feature_id": f.pk, **NUMBERS})
    rows = _rows(change)
    assert rows["Uses"] == ("None", "3 uses, long rest")
    assert rows["Level table"][0] == "None"
    change = changes.approve(change, admin_connection.user)
    f.refresh_from_db()
    assert f.level_table == TABLE and f.uses_count == 3
    changes.undo(change, admin_connection.user)
    f.refresh_from_db()
    assert (f.uses_kind, f.uses_count, f.recharge, f.level_table) == ("", 0, "", {})


def test_update_clears_table(club, fighter, admin_connection):
    f = OptionFeature.objects.create(
        club=club, character_class=fighter, name="Surge", level_table=TABLE
    )
    change, _ = changes.propose(admin_connection, UPDATE, {"feature_id": f.pk, "level_table": {}})
    assert _rows(change)["Level table"][1] == "None"
    changes.approve(change, admin_connection.user)
    f.refresh_from_db()
    assert f.level_table == {}


def test_old_state_without_numbers_applies_and_undoes(club, fighter, admin_connection):
    f = OptionFeature.objects.create(club=club, character_class=fighter, name="Old")
    change, _ = changes.propose(admin_connection, UPDATE, {"feature_id": f.pk, "level": 2})
    change.before = {k: v for k, v in change.before.items() if k not in BLANK}
    change.save()
    assert "Uses" not in _rows(change)
    change = changes.approve(change, admin_connection.user)
    change.applied = {k: v for k, v in change.applied.items() if k not in BLANK}
    change.save()
    changes.undo(change, admin_connection.user)
    f.refresh_from_db()
    assert f.level == 1


def test_update_pending_proposal_with_numbers(call, club, fighter, admin_pair):
    _conn, secret = admin_pair
    change, _ = changes.propose(admin_pair[0], CREATE, _create_raw(fighter))
    payload = _create_raw(fighter, **NUMBERS)
    err, res = call(
        secret, "update_pending_proposal", proposed_change_id=change.pk, payload=payload
    )
    assert not err, res
    change.refresh_from_db()
    assert change.effective_payload["level_table"] == TABLE
    bad = _create_raw(fighter, level_table={"columns": [], "rows": []})
    err, _res = call(secret, "update_pending_proposal", proposed_change_id=change.pk, payload=bad)
    assert err


def test_tool_proposes_numbers(call, club, fighter, admin_pair):
    err, res = call(
        admin_pair[1],
        "propose_option_feature",
        source_type="classes",
        source_id=fighter.pk,
        name="Surge",
        uses_kind="fixed",
        uses_count=2,
        recharge="short",
        level_table=TABLE,
    )
    assert not err, res
    change = ProposedChange.objects.get()
    assert change.payload["uses_count"] == 2
    assert change.payload["level_table"] == TABLE


def test_gm_refused_through_tool(call, gm_connection, fighter):
    err, res = call(
        gm_connection[1],
        "propose_option_feature",
        source_type="classes",
        source_id=fighter.pk,
        name="X",
        uses_kind="fixed",
        uses_count=2,
    )
    assert err and "club admin" in res["content"][0]["text"].lower()
    assert ProposedChange.objects.count() == 0


def test_list_returns_raw_fields(call, gm_connection, club, fighter):
    OptionFeature.objects.create(
        club=club,
        character_class=fighter,
        name="Surge",
        uses_kind="fixed",
        uses_count=3,
        recharge="long",
        level_table=TABLE,
    )
    err, res = call(gm_connection[1], "list_option_features")
    assert not err
    row = res["structuredContent"]["features"][0]
    assert (row["uses_kind"], row["uses_count"], row["uses_ability"]) == ("fixed", 3, "")
    assert row["recharge"] == "long"
    assert row["level_table"] == TABLE


def test_get_character_gives_text_and_values(call, gm_connection, club, fighter, character):
    OptionFeature.objects.create(
        club=club,
        character_class=fighter,
        name="Surge",
        uses_kind="fixed",
        uses_count=3,
        recharge="long",
        level_table=TABLE,
    )
    character.class_option = fighter
    character.level = 5
    character.save()
    err, res = call(gm_connection[1], "get_character", character_id=character.pk)
    assert not err
    feature = next(f for f in res["structuredContent"]["build"]["features"] if f["name"] == "Surge")
    assert feature["uses_text"] == "3 uses, long rest"
    assert feature["level_values"] == {"Energy dice": "6d8"}


@pytest.mark.story("A110")
def test_restore_cost_through_proposal_tools_and_get_character(
    call, admin_pair, gm_connection, fighter, character
):
    connection, secret = admin_pair
    spell_cost = {"kind": "spell_slot", "min_level": 2}
    err, res = call(
        secret,
        "propose_option_feature",
        source_type="classes",
        source_id=fighter.pk,
        name="Surge",
        uses_kind="fixed",
        uses_count=1,
        recharge="short_or_long",
        restore_with=spell_cost,
    )
    assert not err, res
    creation = ProposedChange.objects.get()
    expected = "1 use, short or long rest; or spend a level 2+ spell slot"
    assert _rows(creation)["Uses"][1] == expected
    changes.approve(creation, connection.user)
    feature = OptionFeature.objects.get(name="Surge")
    assert feature.restore_with == spell_cost

    character.class_option = fighter
    character.save()
    err, res = call(gm_connection[1], "get_character", character_id=character.pk)
    assert not err, res
    features = res["structuredContent"]["build"]["features"]
    assert next(row["uses_text"] for row in features if row["name"] == "Surge") == expected

    for fields, expected_cost in (
        ({"restore_with": {"kind": "pact_slot"}}, {"kind": "pact_slot"}),
        ({"description": "A turn of luck"}, {"kind": "pact_slot"}),
        ({"restore_with": {}}, {}),
    ):
        err, res = call(secret, "propose_option_feature_update", feature_id=feature.pk, **fields)
        assert not err, res
        update = ProposedChange.objects.latest("pk")
        changes.approve(update, connection.user)
        feature.refresh_from_db()
        assert feature.restore_with == expected_cost
    changes.undo(ProposedChange.objects.latest("pk"), connection.user)
    feature.refresh_from_db()
    assert feature.restore_with == {"kind": "pact_slot"}


@pytest.mark.story("A111")
def test_table_uses_and_pool_create_update_and_refusal(club, fighter, admin_connection):
    table = {"columns": ["Rages"], "rows": [{"level": 1, "values": ["2"]}]}
    raw = _create_raw(
        fighter, uses_kind="table", recharge="long", level_table=table, resource="rage"
    )
    change, _ = changes.propose(admin_connection, CREATE, raw)
    assert _rows(change)["Uses"][1] == "Uses from the level table (Rage), long rest"
    changes.approve(change, admin_connection.user)
    feature = OptionFeature.objects.get(name="Trait")
    assert (feature.uses_kind, feature.resource) == ("table", "rage")

    update, _ = changes.propose(
        admin_connection, UPDATE, {"feature_id": feature.pk, "resource": "wild_shape"}
    )
    changes.approve(update, admin_connection.user)
    feature.refresh_from_db()
    assert feature.resource == "wild_shape" and feature.uses_kind == "table"

    assert "resource" in _errors(club, CREATE, _create_raw(fighter, resource="nope"))
    assert "resource" in _errors(club, CREATE, _create_raw(fighter, resource="rage"))


@pytest.mark.story("A112")
def test_pool_restore_cost_through_proposal_tools(call, admin_pair, fighter):
    connection, secret = admin_pair
    cost = {"kind": "resource", "resource": "sorcery_points", "amount": 5}
    err, res = call(
        secret,
        "propose_option_feature",
        source_type="classes",
        source_id=fighter.pk,
        name="Surge",
        uses_kind="fixed",
        uses_count=1,
        recharge="long",
        restore_with=cost,
    )
    assert not err, res
    creation = ProposedChange.objects.get()
    assert _rows(creation)["Uses"][1] == "1 use, long rest; or spend 5 Sorcery Points"
    changes.approve(creation, connection.user)
    feature = OptionFeature.objects.get(name="Surge")
    assert feature.restore_with == cost

    updated = {"kind": "resource", "resource": "psionic_energy_dice", "amount": 3}
    err, res = call(
        secret, "propose_option_feature_update", feature_id=feature.pk, restore_with=updated
    )
    assert not err, res
    changes.approve(ProposedChange.objects.latest("pk"), connection.user)
    feature.refresh_from_db()
    assert feature.restore_with == updated

    err, res = call(
        secret,
        "propose_option_feature_update",
        feature_id=feature.pk,
        restore_with=cost | {"resource": "unknown"},
    )
    assert err, res
    assert ProposedChange.objects.count() == 2


@pytest.mark.story("U797")
def test_tool_proposes_and_applies_short_one(call, fighter, admin_pair):
    connection, secret = admin_pair
    err, res = call(
        secret,
        "propose_option_feature",
        source_type="classes",
        source_id=fighter.pk,
        name="Surge",
        uses_kind="fixed",
        uses_count=2,
        recharge="short_one",
    )
    assert not err, res
    changes.approve(ProposedChange.objects.get(), connection.user)
    assert OptionFeature.objects.get(name="Surge").recharge == "short_one"
