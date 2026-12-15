"""Tests for the subclass and feat change kinds (A78)."""

import pytest

from accounts.models import Club, Membership, User
from agent_access.change_kinds import ChangeInvalid, ChangeNotUndoable
from agent_access.change_kinds import get as get_kind
from agent_access.models import ProposedChange
from agent_access.services import changes
from agent_access.tokens import create_token
from character_options.models import CharacterClass, Feat, OptionFeature, Subclass

pytestmark = [pytest.mark.django_db, pytest.mark.story("A78")]

SUB_CREATE = "subclass_create"
SUB_UPDATE = "subclass_update"
FEAT_CREATE = "feat_create"
FEAT_UPDATE = "feat_update"


@pytest.fixture
def admin_token(club):
    user = User.objects.create_user("agent-admin@example.com", password="pw", display_name="AA")
    Membership.objects.create(user=user, club=club, is_game_master=True, is_club_admin=True)
    return create_token(user, club, "Admin agent")


@pytest.fixture
def admin_connection(admin_token):
    return admin_token[0]


@pytest.fixture
def admin_secret(admin_token):
    return admin_token[1]


@pytest.fixture
def admin_user(admin_connection):
    return admin_connection.user


@pytest.fixture
def fighter(club):
    return CharacterClass.objects.create(club=club, name="Fighter")


@pytest.fixture
def champion(club, fighter):
    return Subclass.objects.create(club=club, character_class=fighter, name="Champion")


@pytest.fixture
def alert(club):
    return Feat.objects.create(club=club, name="Alert")


def _errors(club, kind, raw):
    with pytest.raises(ChangeInvalid) as exc:
        get_kind(kind).validate(club, raw)
    return exc.value.errors


def _approved(connection, admin_user, kind, raw):
    change, _ = changes.propose(connection, kind, raw)
    return changes.approve(change, admin_user)


# --- subclass create ---


def test_subclass_create_approve(club, fighter, admin_connection, admin_user):
    change = _approved(
        admin_connection,
        admin_user,
        SUB_CREATE,
        {"class_id": fighter.pk, "name": " Battle Master ", "description": "Tactics."},
    )
    sub = Subclass.objects.get(pk=change.applied["subclass_id"])
    assert sub.name == "Battle Master" and sub.description == "Tactics."
    assert sub.club == club and sub.character_class == fighter
    assert sub.is_srd is False and sub.is_active


def test_subclass_default_sort_order_is_max_plus_ten(club, fighter, admin_connection, admin_user):
    Subclass.objects.create(club=club, character_class=fighter, name="A", sort_order=30)
    change = _approved(
        admin_connection, admin_user, SUB_CREATE, {"class_id": fighter.pk, "name": "B"}
    )
    assert change.applied["sort_order"] == 40


def test_subclass_create_reports_every_error(club):
    errors = _errors(
        club,
        SUB_CREATE,
        {"class_id": "x", "name": " ", "description": 5, "sort_order": -1, "extra": 1},
    )
    assert set(errors) == {"class_id", "name", "description", "sort_order", "unknown"}


def test_subclass_unknown_class_and_other_club(club, fighter):
    other = Club.objects.create(name="Other", slug="other")
    foreign = CharacterClass.objects.create(club=other, name="Foreign")
    assert (
        "No class with id 999999"
        in _errors(club, SUB_CREATE, {"class_id": 999999, "name": "X"})["class_id"]
    )
    assert (
        "in this club"
        in _errors(club, SUB_CREATE, {"class_id": foreign.pk, "name": "X"})["class_id"]
    )


def test_subclass_duplicate_name_per_class(club, fighter, champion):
    wizard = CharacterClass.objects.create(club=club, name="Wizard")
    errors = _errors(club, SUB_CREATE, {"class_id": fighter.pk, "name": "champion"})
    assert "already exists in this class" in errors["name"]
    cleaned = get_kind(SUB_CREATE).validate(club, {"class_id": wizard.pk, "name": "Champion"})
    assert cleaned["name"] == "Champion"


def test_subclass_name_too_long(club, fighter):
    assert (
        "exceeds 60"
        in _errors(club, SUB_CREATE, {"class_id": fighter.pk, "name": "x" * 61})["name"]
    )


# --- subclass update ---


def test_subclass_update_all_fields_and_undo(club, champion, admin_connection, admin_user):
    change = _approved(
        admin_connection,
        admin_user,
        SUB_UPDATE,
        {
            "subclass_id": champion.pk,
            "name": "Paragon",
            "description": "New.",
            "sort_order": 7,
            "is_active": False,
        },
    )
    champion.refresh_from_db()
    assert (champion.name, champion.description, champion.sort_order, champion.is_active) == (
        "Paragon",
        "New.",
        7,
        False,
    )
    changes.undo(change, admin_user)
    champion.refresh_from_db()
    assert champion.name == "Champion" and champion.is_active and champion.description == ""


def test_subclass_reactivate(club, champion, admin_connection, admin_user):
    Subclass.objects.filter(pk=champion.pk).update(is_active=False)
    _approved(
        admin_connection, admin_user, SUB_UPDATE, {"subclass_id": champion.pk, "is_active": True}
    )
    champion.refresh_from_db()
    assert champion.is_active


def test_subclass_update_refusals(club, fighter, champion):
    Subclass.objects.create(club=club, character_class=fighter, name="Other")
    assert (
        "Nothing would change"
        in _errors(club, SUB_UPDATE, {"subclass_id": champion.pk, "name": "Champion"})["fields"]
    )
    assert "fields" in _errors(club, SUB_UPDATE, {"subclass_id": champion.pk})
    assert (
        "already exists"
        in _errors(club, SUB_UPDATE, {"subclass_id": champion.pk, "name": "other"})["name"]
    )
    errors = _errors(club, SUB_UPDATE, {"subclass_id": 999999, "name": "", "is_active": "yes"})
    assert set(errors) == {"subclass_id", "name", "is_active"}


def test_subclass_update_stale(club, champion, admin_connection, admin_user):
    change, _ = changes.propose(
        admin_connection, SUB_UPDATE, {"subclass_id": champion.pk, "name": "Paragon"}
    )
    Subclass.objects.filter(pk=champion.pk).update(sort_order=99)
    with pytest.raises(ChangeInvalid, match="changed since"):
        changes.approve(change, admin_user)


def test_subclass_update_undo_refused_after_edit(club, champion, admin_connection, admin_user):
    change = _approved(
        admin_connection, admin_user, SUB_UPDATE, {"subclass_id": champion.pk, "name": "Paragon"}
    )
    Subclass.objects.filter(pk=champion.pk).update(sort_order=99)
    with pytest.raises(ChangeNotUndoable, match="edited"):
        changes.undo(change, admin_user)


def test_subclass_club_scoping_on_update(club):
    other = Club.objects.create(name="Other", slug="other")
    klass = CharacterClass.objects.create(club=other, name="Foreign")
    sub = Subclass.objects.create(club=other, character_class=klass, name="Foreign Sub")
    assert (
        "in this club"
        in _errors(club, SUB_UPDATE, {"subclass_id": sub.pk, "name": "X"})["subclass_id"]
    )


# --- subclass undo create ---


def test_subclass_undo_create_deletes(club, fighter, admin_connection, admin_user):
    change = _approved(
        admin_connection, admin_user, SUB_CREATE, {"class_id": fighter.pk, "name": "Temp"}
    )
    changes.undo(change, admin_user)
    assert not Subclass.objects.filter(name="Temp").exists()


def test_subclass_undo_create_refused_after_edit(club, fighter, admin_connection, admin_user):
    change = _approved(
        admin_connection, admin_user, SUB_CREATE, {"class_id": fighter.pk, "name": "Temp"}
    )
    Subclass.objects.filter(name="Temp").update(description="edited")
    with pytest.raises(ChangeNotUndoable, match="edited"):
        changes.undo(change, admin_user)


def test_subclass_undo_create_refused_with_feature(club, fighter, admin_connection, admin_user):
    change = _approved(
        admin_connection, admin_user, SUB_CREATE, {"class_id": fighter.pk, "name": "Temp"}
    )
    sub = Subclass.objects.get(name="Temp")
    OptionFeature.objects.create(club=club, subclass=sub, name="Feat", level=3)
    with pytest.raises(ChangeNotUndoable, match="features"):
        changes.undo(change, admin_user)
    assert Subclass.objects.filter(pk=sub.pk).exists()


def test_subclass_undo_create_refused_when_picked(
    club, fighter, admin_connection, admin_user, monkeypatch
):
    change = _approved(
        admin_connection, admin_user, SUB_CREATE, {"class_id": fighter.pk, "name": "Temp"}
    )
    monkeypatch.setattr("character_options.services.pick_usage", lambda obj: (1, 0))
    with pytest.raises(ChangeNotUndoable, match="picked"):
        changes.undo(change, admin_user)


def test_subclass_diff_in_plain_words(club, fighter, champion, admin_connection):
    change, _ = changes.propose(
        admin_connection, SUB_CREATE, {"class_id": fighter.pk, "name": "New"}
    )
    rows = {r.label: r.after for r in get_kind(SUB_CREATE).diff(change)}
    assert rows["Class"] == "Fighter" and rows["Sort order"] == "End of list"
    change, _ = changes.propose(
        admin_connection, SUB_UPDATE, {"subclass_id": champion.pk, "is_active": False}
    )
    rows = {r.label: (r.before, r.after) for r in get_kind(SUB_UPDATE).diff(change)}
    assert rows["Active"] == ("Yes", "No") and rows["Class"] == ("Fighter", "Fighter")


# --- feat create ---


def test_feat_create_approve(club, admin_connection, admin_user):
    change = _approved(
        admin_connection,
        admin_user,
        FEAT_CREATE,
        {"name": "Lucky", "category": "origin", "prerequisite": "None", "repeatable": True},
    )
    feat = Feat.objects.get(pk=change.applied["feat_id"])
    assert feat.club == club and feat.is_srd is False and feat.category == "origin"
    assert feat.repeatable and feat.prerequisite == "None"


def test_feat_create_tool_defaults_accepted(club, admin_connection, admin_user):
    change = _approved(
        admin_connection,
        admin_user,
        FEAT_CREATE,
        {"name": "Plain", "category": "general", "repeatable": False, "description": ""},
    )
    assert Feat.objects.get(pk=change.applied["feat_id"]).sort_order == 10


def test_feat_create_reports_every_error(club):
    errors = _errors(
        club,
        FEAT_CREATE,
        {
            "name": "",
            "category": "bogus",
            "prerequisite": "x" * 201,
            "repeatable": "yes",
            "description": 1,
            "sort_order": "a",
        },
    )
    assert set(errors) == {
        "name",
        "category",
        "prerequisite",
        "repeatable",
        "description",
        "sort_order",
    }


def test_feat_name_required_when_missing(club):
    assert "name" in _errors(club, FEAT_CREATE, {"category": "general"})


def test_feat_duplicate_name_and_scoping(club, alert):
    other = Club.objects.create(name="Other", slug="other")
    Feat.objects.create(club=other, name="Tough")
    assert "already exists" in _errors(club, FEAT_CREATE, {"name": "ALERT"})["name"]
    assert get_kind(FEAT_CREATE).validate(club, {"name": "Tough"})["name"] == "Tough"


# --- feat update ---


def test_feat_update_all_fields_and_undo(club, alert, admin_connection, admin_user):
    change = _approved(
        admin_connection,
        admin_user,
        FEAT_UPDATE,
        {
            "feat_id": alert.pk,
            "name": "Vigilant",
            "category": "epic_boon",
            "prerequisite": "Level 19",
            "repeatable": True,
            "description": "d",
            "sort_order": 3,
            "is_active": False,
        },
    )
    alert.refresh_from_db()
    assert (alert.name, alert.category, alert.repeatable, alert.is_active) == (
        "Vigilant",
        "epic_boon",
        True,
        False,
    )
    changes.undo(change, admin_user)
    alert.refresh_from_db()
    assert alert.name == "Alert" and alert.category == "general" and alert.is_active
    assert not alert.repeatable and alert.prerequisite == ""


def test_feat_update_refusals(club, alert):
    Feat.objects.create(club=club, name="Tough")
    assert (
        "Nothing would change"
        in _errors(club, FEAT_UPDATE, {"feat_id": alert.pk, "name": "Alert"})["fields"]
    )
    assert "fields" in _errors(club, FEAT_UPDATE, {"feat_id": alert.pk})
    assert (
        "already exists"
        in _errors(club, FEAT_UPDATE, {"feat_id": alert.pk, "name": "tough"})["name"]
    )
    errors = _errors(club, FEAT_UPDATE, {"feat_id": 999999, "category": "x"})
    assert set(errors) == {"feat_id", "category"}


def test_feat_update_club_scoping(club):
    other = Club.objects.create(name="Other", slug="other")
    feat = Feat.objects.create(club=other, name="Foreign")
    assert (
        "in this club" in _errors(club, FEAT_UPDATE, {"feat_id": feat.pk, "name": "X"})["feat_id"]
    )


def test_feat_update_stale(club, alert, admin_connection, admin_user):
    change, _ = changes.propose(admin_connection, FEAT_UPDATE, {"feat_id": alert.pk, "name": "New"})
    Feat.objects.filter(pk=alert.pk).update(description="edited")
    with pytest.raises(ChangeInvalid, match="changed since"):
        changes.approve(change, admin_user)


def test_feat_undo_update_refused_when_old_name_taken(club, alert, admin_connection, admin_user):
    change = _approved(
        admin_connection, admin_user, FEAT_UPDATE, {"feat_id": alert.pk, "name": "New"}
    )
    Feat.objects.create(club=club, name="Alert")
    with pytest.raises(ChangeNotUndoable, match="old name"):
        changes.undo(change, admin_user)


# --- feat undo create ---


def test_feat_undo_create_deletes(club, admin_connection, admin_user):
    change = _approved(admin_connection, admin_user, FEAT_CREATE, {"name": "Temp"})
    changes.undo(change, admin_user)
    assert not Feat.objects.filter(name="Temp").exists()


def test_feat_undo_create_refused_after_edit(club, admin_connection, admin_user):
    change = _approved(admin_connection, admin_user, FEAT_CREATE, {"name": "Temp"})
    Feat.objects.filter(name="Temp").update(prerequisite="edited")
    with pytest.raises(ChangeNotUndoable, match="edited"):
        changes.undo(change, admin_user)


def test_feat_undo_create_refused_when_picked(club, admin_connection, admin_user, monkeypatch):
    change = _approved(admin_connection, admin_user, FEAT_CREATE, {"name": "Temp"})
    monkeypatch.setattr("character_options.services.pick_usage", lambda obj: (2, 0))
    with pytest.raises(ChangeNotUndoable, match="picked"):
        changes.undo(change, admin_user)


def test_feat_diff_in_plain_words(club, alert, admin_connection):
    change, _ = changes.propose(
        admin_connection, FEAT_CREATE, {"name": "Lucky", "category": "fighting_style"}
    )
    rows = {r.label: r.after for r in get_kind(FEAT_CREATE).diff(change)}
    assert rows["Category"] == "Fighting Style" and rows["Repeatable"] == "No"
    change, _ = changes.propose(
        admin_connection, FEAT_UPDATE, {"feat_id": alert.pk, "repeatable": True}
    )
    rows = {r.label: (r.before, r.after) for r in get_kind(FEAT_UPDATE).diff(change)}
    assert rows["Repeatable"] == ("No", "Yes")


# --- game master refused ---


@pytest.mark.parametrize(
    "kind,raw",
    [
        (SUB_CREATE, {"class_id": 1, "name": "X"}),
        (SUB_UPDATE, {"subclass_id": 1, "name": "X"}),
        (FEAT_CREATE, {"name": "X"}),
        (FEAT_UPDATE, {"feat_id": 1, "name": "X"}),
    ],
)
def test_gm_connection_refused(gm_connection, kind, raw):
    with pytest.raises(ChangeInvalid, match="club admin"):
        changes.propose(gm_connection[0], kind, raw)
    assert ProposedChange.objects.count() == 0


@pytest.mark.parametrize(
    "tool,kwargs",
    [
        ("propose_subclass", {"class_id": 1, "name": "X"}),
        ("propose_subclass_update", {"subclass_id": 1, "name": "X"}),
        ("propose_feat", {"name": "X"}),
        ("propose_feat_update", {"feat_id": 1, "name": "X"}),
    ],
)
def test_gm_refused_through_tool(call, gm_connection, tool, kwargs):
    err, res = call(gm_connection[1], tool, **kwargs)
    assert err and "club admin" in res["content"][0]["text"].lower()
    assert ProposedChange.objects.count() == 0


def test_admin_proposes_through_tool(call, admin_secret, club, fighter):
    err, res = call(admin_secret, "propose_subclass", class_id=fighter.pk, name="Via Tool")
    assert not err
    assert ProposedChange.objects.filter(kind=SUB_CREATE).count() == 1
    err, res = call(admin_secret, "propose_feat", name="Via Tool")
    assert not err
