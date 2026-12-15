"""Tests for the class role on option feature proposals (A81)."""

import pytest

from accounts.models import Membership, User
from agent_access.change_kinds import ChangeInvalid
from agent_access.change_kinds import get as get_kind
from agent_access.models import ProposedChange
from agent_access.services import changes
from agent_access.tokens import create_token
from character_options.models import CharacterClass, OptionFeature, Species

pytestmark = [pytest.mark.django_db, pytest.mark.story("A81")]

CREATE = "option_feature_create"
UPDATE = "option_feature_update"


@pytest.fixture
def admin_connection(club):
    user = User.objects.create_user("agent-admin@example.com", password="pw", display_name="AA")
    Membership.objects.create(user=user, club=club, is_game_master=True, is_club_admin=True)
    return create_token(user, club, "Admin agent")[0]


@pytest.fixture
def fighter(club):
    return CharacterClass.objects.create(club=club, name="Fighter")


@pytest.fixture
def elf(club):
    return Species.objects.create(club=club, name="Elf")


def _errors(club, kind, raw):
    with pytest.raises(ChangeInvalid) as exc:
        get_kind(kind).validate(club, raw)
    return exc.value.errors


def _create_raw(source_type, source, **extra):
    return {"source_type": source_type, "source_id": source.pk, "name": "Trait", **extra}


def test_create_with_role_applies(club, fighter, admin_connection):
    change, _ = changes.propose(
        admin_connection, CREATE, _create_raw("classes", fighter, class_role="added")
    )
    rows = {r.label: r.after for r in get_kind(CREATE).diff(change)}
    assert rows["Class role"] == "Added class only"
    change = changes.approve(change, admin_connection.user)
    assert OptionFeature.objects.get(name="Trait").class_role == "added"
    assert change.applied["class_role"] == "added"


def test_create_defaults_to_any(club, fighter, admin_connection):
    change, _ = changes.propose(admin_connection, CREATE, _create_raw("classes", fighter))
    changes.approve(change, admin_connection.user)
    assert OptionFeature.objects.get(name="Trait").class_role == "any"


def test_update_sets_role_and_undoes(club, fighter, admin_connection):
    f = OptionFeature.objects.create(club=club, character_class=fighter, name="Saves")
    change, _ = changes.propose(
        admin_connection, UPDATE, {"feature_id": f.pk, "class_role": "first"}
    )
    rows = {r.label: (r.before, r.after) for r in get_kind(UPDATE).diff(change)}
    assert rows["Class role"] == ("Any class level", "First class only")
    change = changes.approve(change, admin_connection.user)
    f.refresh_from_db()
    assert f.class_role == "first"
    changes.undo(change, admin_connection.user)
    f.refresh_from_db()
    assert f.class_role == "any"


def test_role_on_species_feature_refused(club, elf, admin_connection):
    errors = _errors(club, CREATE, _create_raw("species", elf, class_role="first"))
    assert "class_role" in errors
    f = OptionFeature.objects.create(club=club, species=elf, name="Darkvision")
    errors = _errors(club, UPDATE, {"feature_id": f.pk, "class_role": "added"})
    assert "class_role" in errors


@pytest.mark.parametrize("bad", ["bogus", ["first"], 3])
def test_bad_role_refused(club, fighter, bad):
    assert "class_role" in _errors(club, CREATE, _create_raw("classes", fighter, class_role=bad))


def test_old_state_without_role_still_applies_and_undoes(club, fighter, admin_connection):
    f = OptionFeature.objects.create(club=club, character_class=fighter, name="Old")
    change, _ = changes.propose(admin_connection, UPDATE, {"feature_id": f.pk, "level": 2})
    change.before = {k: v for k, v in change.before.items() if k != "class_role"}
    change.save()
    change = changes.approve(change, admin_connection.user)
    change.applied = {k: v for k, v in change.applied.items() if k != "class_role"}
    change.save()
    changes.undo(change, admin_connection.user)
    f.refresh_from_db()
    assert f.level == 1


def test_gm_refused_through_tool(call, gm_connection, fighter):
    err, res = call(
        gm_connection[1],
        "propose_option_feature",
        source_type="classes",
        source_id=fighter.pk,
        name="X",
        class_role="first",
    )
    assert err and "club admin" in res["content"][0]["text"].lower()
    assert ProposedChange.objects.count() == 0


def test_list_returns_role(call, gm_connection, club, fighter):
    OptionFeature.objects.create(
        club=club, character_class=fighter, name="Saves", class_role="first"
    )
    err, res = call(gm_connection[1], "list_option_features")
    assert not err
    assert res["structuredContent"]["features"][0]["class_role"] == "first"
