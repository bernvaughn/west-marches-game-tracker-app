"""Tests for the option_feature_create and option_feature_update change kinds (A79)."""

import pytest

from accounts.models import Club, Membership, User
from agent_access.change_kinds import ChangeInvalid, ChangeNotUndoable
from agent_access.change_kinds import get as get_kind
from agent_access.models import ProposedChange
from agent_access.services import changes
from agent_access.tokens import create_token
from character_options import rules
from character_options.models import (
    Background,
    CharacterClass,
    FeatureOption,
    OptionFeature,
    Species,
    Subclass,
)

pytestmark = [pytest.mark.django_db, pytest.mark.story("A79")]

CREATE = "option_feature_create"
UPDATE = "option_feature_update"


@pytest.fixture
def admin_connection(club):
    user = User.objects.create_user("agent-admin@example.com", password="pw", display_name="AA")
    Membership.objects.create(user=user, club=club, is_game_master=True, is_club_admin=True)
    return create_token(user, club, "Admin agent")[0]


@pytest.fixture
def admin_user(admin_connection):
    return admin_connection.user


@pytest.fixture
def fighter(club):
    return CharacterClass.objects.create(club=club, name="Fighter")


def _errors(club, kind, raw):
    with pytest.raises(ChangeInvalid) as exc:
        get_kind(kind).validate(club, raw)
    return exc.value.errors


def _approved(connection, admin_user, kind, raw):
    change, _ = changes.propose(connection, kind, raw)
    return changes.approve(change, admin_user)


@pytest.mark.parametrize(
    "model,source_type,field",
    [
        (Species, "species", "species"),
        (CharacterClass, "classes", "character_class"),
        (Background, "backgrounds", "background"),
    ],
)
def test_create_for_each_source_type(club, admin_connection, admin_user, model, source_type, field):
    source = model.objects.create(club=club, name="Src")
    change = _approved(
        admin_connection,
        admin_user,
        CREATE,
        {"source_type": source_type, "source_id": source.pk, "name": "Trait", "level": 1},
    )
    feature = OptionFeature.objects.get(pk=change.applied["feature_id"])
    assert getattr(feature, field) == source and feature.club == club


def test_create_for_subclass(club, admin_connection, admin_user, fighter):
    sub = Subclass.objects.create(club=club, character_class=fighter, name="Champion")
    change = _approved(
        admin_connection,
        admin_user,
        CREATE,
        {"source_type": "subclasses", "source_id": sub.pk, "name": "Crit", "level": 3},
    )
    assert OptionFeature.objects.get(pk=change.applied["feature_id"]).subclass == sub


def test_create_with_grants_skill_choice(club, admin_connection, admin_user, fighter):
    change = _approved(
        admin_connection,
        admin_user,
        CREATE,
        {
            "source_type": "classes",
            "source_id": fighter.pk,
            "name": "Skills",
            "level": 1,
            "grants_skills": ["athletics"],
            "grants_saves": ["strength"],
            "choice_kind": "skill",
            "choice_count": 2,
            "choice_from": ["stealth", "acrobatics"],
        },
    )
    f = OptionFeature.objects.get(pk=change.applied["feature_id"])
    assert f.grants_skills == ["athletics"] and f.grants_saves == ["strength"]
    assert (f.choice_kind, f.choice_count) == ("skill", 2)


def test_create_with_option_choice(club, admin_connection, admin_user, fighter):
    change = _approved(
        admin_connection,
        admin_user,
        CREATE,
        {
            "source_type": "classes",
            "source_id": fighter.pk,
            "name": "Style",
            "level": 1,
            "choice_kind": "option",
            "choice_count": 1,
            "options": [{"name": "Archery", "description": "+2"}, {"name": "Defense"}],
        },
    )
    f = OptionFeature.objects.get(pk=change.applied["feature_id"])
    assert [o.name for o in f.options.all()] == ["Archery", "Defense"]
    assert f.options.first().description == "+2"


def test_create_refusals_collect_every_error(club, fighter):
    species = Species.objects.create(club=club, name="Elf")
    errors = _errors(
        club,
        CREATE,
        {
            "source_type": "species",
            "source_id": species.pk,
            "name": "X",
            "level": 21,
            "grants_skills": ["nope"],
            "choice_kind": "subclass",
            "choice_count": 1,
            "bogus": 1,
        },
    )
    assert {"level", "grants_skills", "choice_kind", "unknown"} <= set(errors)


def test_second_active_subclass_choice_refused(club, fighter):
    OptionFeature.objects.create(
        club=club, character_class=fighter, name="Sub", choice_kind="subclass", choice_count=1
    )
    errors = _errors(
        club,
        CREATE,
        {
            "source_type": "classes",
            "source_id": fighter.pk,
            "name": "Sub2",
            "choice_kind": "subclass",
            "choice_count": 1,
        },
    )
    assert "choice_kind" in errors


def test_option_rules(club, fighter):
    base = {"source_type": "classes", "source_id": fighter.pk, "name": "F"}
    assert "options" in _errors(club, CREATE, {**base, "options": [{"name": "A"}]})
    assert "options" in _errors(club, CREATE, {**base, "choice_kind": "option", "choice_count": 1})
    dup = {**base, "choice_kind": "option", "choice_count": 1}
    dup["options"] = [{"name": "A"}, {"name": "a"}]
    assert "options" in _errors(club, CREATE, dup)


def test_unknown_source_and_other_club(club, fighter):
    other = Club.objects.create(name="Other", slug="other")
    foreign = CharacterClass.objects.create(club=other, name="Wizard")
    errors = _errors(club, CREATE, {"source_type": "classes", "source_id": foreign.pk, "name": "X"})
    assert "source_id" in errors
    feature = OptionFeature.objects.create(club=other, character_class=foreign, name="F")
    assert "feature_id" in _errors(club, UPDATE, {"feature_id": feature.pk, "name": "Z"})


def _feature_with_options(club, fighter):
    f = OptionFeature.objects.create(
        club=club, character_class=fighter, name="Style", choice_kind="option", choice_count=1
    )
    FeatureOption.objects.create(feature=f, name="Archery", sort_order=0)
    FeatureOption.objects.create(feature=f, name="Defense", sort_order=1)
    return f


def test_update_adds_keeps_and_archives_options(club, fighter, admin_connection, admin_user):
    f = _feature_with_options(club, fighter)
    _approved(
        admin_connection,
        admin_user,
        UPDATE,
        {
            "feature_id": f.pk,
            "options": [{"name": "archery", "description": "d"}, {"name": "Dueling"}],
        },
    )
    opts = {o.name: o for o in f.options.all()}
    assert opts["Archery"].description == "d" and opts["Archery"].is_active
    assert opts["Dueling"].is_active and not opts["Defense"].is_active


def test_update_archives_picked_option_not_deleted(club, fighter, admin_connection, admin_user):
    f = _feature_with_options(club, fighter)
    defense = f.options.get(name="Defense")
    _approved(
        admin_connection, admin_user, UPDATE, {"feature_id": f.pk, "options": [{"name": "Archery"}]}
    )
    assert FeatureOption.objects.filter(pk=defense.pk, is_active=False).exists()


def test_update_nothing_would_change_and_empty(club, fighter):
    f = _feature_with_options(club, fighter)
    assert "fields" in _errors(club, UPDATE, {"feature_id": f.pk, "name": "Style"})
    assert "fields" in _errors(club, UPDATE, {"feature_id": f.pk})


def test_update_cannot_clear_options_of_option_choice(club, fighter):
    f = _feature_with_options(club, fighter)
    assert "options" in _errors(club, UPDATE, {"feature_id": f.pk, "options": []})


def test_undo_update_restores_state(club, fighter, admin_connection, admin_user):
    f = _feature_with_options(club, fighter)
    change = _approved(
        admin_connection,
        admin_user,
        UPDATE,
        {"feature_id": f.pk, "level": 4, "options": [{"name": "Archery"}, {"name": "New"}]},
    )
    changes.undo(change, admin_user)
    f.refresh_from_db()
    assert f.level == 1
    assert {o.name: o.is_active for o in f.options.all()} == {"Archery": True, "Defense": True}


def test_undo_create_deletes_and_refuses_after_edit(club, fighter, admin_connection, admin_user):
    raw = {"source_type": "classes", "source_id": fighter.pk, "name": "Tmp"}
    change = _approved(admin_connection, admin_user, CREATE, raw)
    changes.undo(change, admin_user)
    assert not OptionFeature.objects.filter(name="Tmp").exists()

    raw["name"] = "Tmp2"
    change = _approved(admin_connection, admin_user, CREATE, raw)
    OptionFeature.objects.filter(pk=change.applied["feature_id"]).update(level=5)
    with pytest.raises(ChangeNotUndoable, match="edited"):
        changes.undo(change, admin_user)


def test_undo_create_refused_with_pick(club, fighter, admin_connection, admin_user, monkeypatch):
    change = _approved(
        admin_connection,
        admin_user,
        CREATE,
        {"source_type": "classes", "source_id": fighter.pk, "name": "Tmp"},
    )
    monkeypatch.setattr("character_options.services.pick_usage", lambda obj: (1, 0))
    with pytest.raises(ChangeNotUndoable, match="picks"):
        changes.undo(change, admin_user)
    assert OptionFeature.objects.filter(name="Tmp").exists()


def test_stale_apply_refused(club, fighter, admin_connection, admin_user):
    f = _feature_with_options(club, fighter)
    change, _ = changes.propose(admin_connection, UPDATE, {"feature_id": f.pk, "level": 3})
    OptionFeature.objects.filter(pk=f.pk).update(level=2)
    with pytest.raises(ChangeInvalid, match="changed since"):
        changes.approve(change, admin_user)


def test_gm_connection_refused(club, fighter, gm_connection):
    with pytest.raises(ChangeInvalid, match="club admin"):
        changes.propose(
            gm_connection[0],
            CREATE,
            {"source_type": "classes", "source_id": fighter.pk, "name": "X"},
        )
    assert ProposedChange.objects.count() == 0


def test_gm_refused_through_tool(call, gm_connection, fighter):
    err, res = call(
        gm_connection[1],
        "propose_option_feature",
        source_type="classes",
        source_id=fighter.pk,
        name="X",
    )
    assert err and "club admin" in res["content"][0]["text"].lower()
    assert ProposedChange.objects.count() == 0


def test_diff_in_plain_words(club, fighter, admin_connection):
    change, _ = changes.propose(
        admin_connection,
        CREATE,
        {
            "source_type": "classes",
            "source_id": fighter.pk,
            "name": "Skills",
            "grants_skills": ["athletics"],
            "grants_saves": ["strength"],
            "choice_kind": "skill",
            "choice_count": 2,
            "choice_from": ["stealth", "athletics"],
        },
    )
    rows = {r.label: r.after for r in get_kind(CREATE).diff(change)}
    assert rows["Source"] == "Class: Fighter"
    assert rows["Skill proficiencies"] == "Athletics"
    assert rows["Choice"] == "Pick 2 skills from Stealth, Athletics"
    assert rows["Saving throws"] != "None"


def test_update_diff_lists_options(club, fighter, admin_connection):
    f = _feature_with_options(club, fighter)
    change, _ = changes.propose(
        admin_connection,
        UPDATE,
        {"feature_id": f.pk, "options": [{"name": "Archery"}, {"name": "X"}]},
    )
    rows = {r.label: r.after for r in get_kind(UPDATE).diff(change)}
    assert rows["Options"] == "Added: X. Archived: Defense. Changed: none."


def test_mcp_tool_grants_create_and_update(call, client, club, fighter, admin_user):
    _, secret = create_token(admin_user, club, "Tool grants")
    err, result = call(
        secret,
        "propose_option_feature",
        source_type="classes",
        source_id=fighter.pk,
        name="Kit",
        grants_tools=["herbalism_kit"],
    )
    assert not err, result
    proposal = result["structuredContent"]
    assert proposal["payload"]["grants_tools"] == ["herbalism_kit"]
    change = ProposedChange.objects.get(pk=proposal["proposed_change_id"])
    client.force_login(admin_user)
    response = client.get(f"/c/{club.slug}/agent/proposed-changes/{change.pk}/")
    assert response.status_code == 200
    assert "Tool proficiencies" in response.content.decode()
    assert "Herbalism Kit" in response.content.decode()

    change = changes.approve(change, admin_user)
    feature = OptionFeature.objects.get(pk=change.applied["feature_id"])
    assert feature.grants_tools == ["herbalism_kit"]

    err, result = call(
        secret, "propose_option_feature_update", feature_id=feature.pk, grants_tools=["lute"]
    )
    assert not err, result
    change = ProposedChange.objects.get(pk=result["structuredContent"]["proposed_change_id"])
    row = next(r for r in get_kind(UPDATE).diff(change) if r.label == "Tool proficiencies")
    assert (row.before, row.after) == (rules.tool_label("herbalism_kit"), rules.tool_label("lute"))
    change = changes.approve(change, admin_user)
    feature.refresh_from_db()
    assert feature.grants_tools == ["lute"]
    changes.undo(change, admin_user)
    feature.refresh_from_db()
    assert feature.grants_tools == ["herbalism_kit"]


def test_mcp_rejects_unknown_tool_key(call, club, fighter, admin_user):
    _, secret = create_token(admin_user, club, "Tool validation")
    err, result = call(
        secret,
        "propose_option_feature",
        source_type="classes",
        source_id=fighter.pk,
        name="Kit",
        grants_tools=["unknown_tool"],
    )
    assert err, result
    assert "grants_tools" in result["content"][0]["text"]
    assert not ProposedChange.objects.exists()


def test_legacy_update_without_tool_snapshot_applies(club, fighter, admin_connection, admin_user):
    feature = OptionFeature.objects.create(club=club, character_class=fighter, name="Kit")
    change, _ = changes.propose(admin_connection, UPDATE, {"feature_id": feature.pk, "level": 3})
    change.before.pop("grants_tools", None)
    change.save(update_fields=["before"])
    change.refresh_from_db()
    change = changes.approve(change, admin_user)
    feature.refresh_from_db()
    assert (feature.level, feature.grants_tools) == (3, [])

    change.applied.pop("grants_tools", None)
    change.save(update_fields=["applied"])
    change.refresh_from_db()
    changes.undo(change, admin_user)
    feature.refresh_from_db()
    assert (feature.level, feature.grants_tools) == (1, [])


def test_mcp_nested_subclass_feature_grants_tools(call, club, fighter, admin_user):
    _, secret = create_token(admin_user, club, "Nested tool grants")
    err, result = call(
        secret,
        "propose_subclass",
        class_id=fighter.pk,
        name="Champion",
        features=[{"name": "Instrument", "level": 3, "grants_tools": ["lute"]}],
    )
    assert not err, result
    change = ProposedChange.objects.get(pk=result["structuredContent"]["proposed_change_id"])
    changes.approve(change, admin_user)
    feature = OptionFeature.objects.get(subclass__name="Champion", name="Instrument", club=club)
    assert feature.grants_tools == ["lute"]


@pytest.mark.story("U840")
def test_tool_choice_kinds_through_a_proposal(club, admin_connection, admin_user, fighter):
    raw = {
        "source_type": "classes",
        "source_id": fighter.pk,
        "name": "Specialized Design",
        "level": 1,
        "choice_kind": "tool",
        "choice_count": 1,
        "choice_from": ["thieves_tools"],
    }
    assert "choice_from" in _errors(club, CREATE, {**raw, "choice_from": ["stealth"]})
    change, _ = changes.propose(admin_connection, CREATE, raw)
    rows = get_kind(CREATE).diff(change)
    assert "Pick 1 tool from Thieves' Tools" in str(rows)
    both = {**raw, "name": "Versatility", "choice_kind": "skill_tool"}
    both["choice_from"] = ["stealth", "thieves_tools"]
    done = _approved(admin_connection, admin_user, CREATE, both)
    assert OptionFeature.objects.get(pk=done.applied["feature_id"]).choice_kind == "skill_tool"


@pytest.mark.story("U840")
def test_describe_mcp_names_the_tool_kinds(club):
    from agent_access.mcp.tools_describe import describe_mcp

    class Ctx:
        pass

    Ctx.club = club
    assert "skill_tool" in str(describe_mcp(Ctx(), tool="propose_option_feature"))
    assert "skill_tool" in str(describe_mcp(Ctx(), tool="propose_option_feature_update"))


@pytest.mark.story("U2377")
def test_approved_change_marks_srd_option(club, fighter, admin_connection, admin_user):
    feature = _feature_with_options(club, fighter)
    feature.options.update(is_srd=True)
    _approved(
        admin_connection,
        admin_user,
        UPDATE,
        {
            "feature_id": feature.pk,
            "options": [{"name": "Archery", "description": "Club rule"}, {"name": "Defense"}],
        },
    )
    assert feature.options.get(name="Archery").srd_edited
    assert not feature.options.get(name="Defense").srd_edited
