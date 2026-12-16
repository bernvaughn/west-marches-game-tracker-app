"""Tests for the edition of agent feature proposals (A84, A85, A89)."""

import pytest

from accounts.models import Membership, User
from agent_access.change_kinds import ChangeInvalid
from agent_access.change_kinds import get as get_kind
from agent_access.change_kinds.option_feature import clean_nested_feature
from agent_access.models import ProposedChange
from agent_access.services import changes
from agent_access.services.validate import validate_proposal
from agent_access.tokens import create_token
from character_build.models import CharacterChoice
from character_options.models import CharacterClass, OptionFeature, Subclass

pytestmark = pytest.mark.django_db

CREATE = "option_feature_create"
UPDATE = "option_feature_update"


@pytest.fixture
def admin_token(club):
    user = User.objects.create_user("ed-admin@example.com", password="pw", display_name="EA")
    Membership.objects.create(user=user, club=club, is_game_master=True, is_club_admin=True)
    return create_token(user, club, "Admin agent")


@pytest.fixture
def admin_connection(admin_token):
    return admin_token[0]


@pytest.fixture
def fighter(club):
    return CharacterClass.objects.create(club=club, name="Fighter")


@pytest.fixture
def sub24(club, fighter):
    return Subclass.objects.create(
        club=club, character_class=fighter, name="Champion", edition="2024"
    )


def _raw(source, **extra):
    return {"source_type": "classes", "source_id": source.pk, "name": "Trait", **extra}


def _sub_raw(source, **extra):
    return {"source_type": "subclasses", "source_id": source.pk, "name": "Trait", **extra}


def _errors(club, kind, raw):
    with pytest.raises(ChangeInvalid) as exc:
        get_kind(kind).validate(club, raw)
    return exc.value.errors


def _approve(connection, kind, raw):
    change, _ = changes.propose(connection, kind, raw)
    return changes.approve(change, connection.user)


@pytest.mark.story("A84")
def test_same_name_in_two_editions_on_both_source(club, fighter, admin_connection):
    _approve(admin_connection, CREATE, _raw(fighter, edition="2014"))
    _approve(admin_connection, CREATE, _raw(fighter, edition="2024"))
    assert set(OptionFeature.objects.values_list("edition", flat=True)) == {"2014", "2024"}
    errors = _errors(club, CREATE, _raw(fighter, edition="both"))
    assert "for 2024 rules" in errors["name"] or "for 2014 rules" in errors["name"]


@pytest.mark.story("A85")
def test_row_clash_names_the_edition(club, fighter, admin_connection):
    _approve(admin_connection, CREATE, _raw(fighter, edition="2024"))
    errors = _errors(club, CREATE, _raw(fighter, edition="2024"))
    assert "for 2024 rules" in errors["name"]
    assert _errors(club, CREATE, _raw(fighter))["name"].endswith("for 2024 rules.")


@pytest.mark.story("A84")
def test_missing_edition_takes_source_edition(club, sub24, admin_connection):
    cleaned = get_kind(CREATE).validate(club, _sub_raw(sub24))
    assert cleaned["edition"] == "2024"
    _approve(admin_connection, CREATE, _sub_raw(sub24))
    assert OptionFeature.objects.get(name="Trait").edition == "2024"


@pytest.mark.story("A84")
@pytest.mark.parametrize("edition", ["2014", "both", ""])
def test_uncovered_edition_refused(club, sub24, edition):
    assert "edition" in _errors(club, CREATE, _sub_raw(sub24, edition=edition))


@pytest.mark.story("A84")
def test_both_and_empty_store_empty(club, fighter):
    assert get_kind(CREATE).validate(club, _raw(fighter, edition="both"))["edition"] == ""
    assert get_kind(CREATE).validate(club, _raw(fighter, edition=""))["edition"] == ""
    assert "edition" in _errors(club, CREATE, _raw(fighter, edition="2020"))


@pytest.mark.story("A84")
def test_update_keeps_and_changes_edition(club, fighter, admin_connection):
    feature = OptionFeature.objects.create(
        club=club, character_class=fighter, name="Saves", edition="2014"
    )
    cleaned = get_kind(UPDATE).validate(club, {"feature_id": feature.pk, "level": 3})
    assert "edition" not in cleaned
    change, _ = changes.propose(admin_connection, UPDATE, {"feature_id": feature.pk, "level": 3})
    changes.approve(change, admin_connection.user)
    feature.refresh_from_db()
    assert feature.edition == "2014"
    change, _ = changes.propose(
        admin_connection, UPDATE, {"feature_id": feature.pk, "edition": "2024"}
    )
    rows = {r.label: (r.before, r.after) for r in get_kind(UPDATE).diff(change)}
    assert rows["Edition"] == ("2014 rules", "2024 rules")
    changes.approve(change, admin_connection.user)
    feature.refresh_from_db()
    assert feature.edition == "2024"
    assert "edition" in _errors(club, UPDATE, {"feature_id": feature.pk, "edition": "x"})


@pytest.mark.story("A84")
def test_update_to_uncovered_edition_refused(club, sub24):
    feature = OptionFeature.objects.create(club=club, subclass=sub24, name="Hit", edition="2024")
    assert "edition" in _errors(club, UPDATE, {"feature_id": feature.pk, "edition": "2014"})


@pytest.mark.story("A85")
def test_pending_create_clash(club, fighter, admin_connection):
    changes.propose(admin_connection, CREATE, _raw(fighter, edition="2024"))
    with pytest.raises(ChangeInvalid) as exc:
        changes.propose(admin_connection, CREATE, _raw(fighter, edition="both"))
    assert "for 2024 rules" in exc.value.errors["name"]
    changes.propose(admin_connection, CREATE, _raw(fighter, edition="2014"))
    result = validate_proposal(admin_connection, CREATE, _raw(fighter, edition="2024"))
    assert not result["valid"]
    assert any("pending proposal" in e for e in result["errors"])


@pytest.mark.story("A85")
def test_pending_update_rename_clash(club, fighter, admin_connection):
    feature = OptionFeature.objects.create(
        club=club, character_class=fighter, name="Old", edition="2024"
    )
    changes.propose(admin_connection, UPDATE, {"feature_id": feature.pk, "name": "Trait"})
    with pytest.raises(ChangeInvalid):
        changes.propose(admin_connection, CREATE, _raw(fighter, edition="2024"))
    changes.propose(admin_connection, CREATE, _raw(fighter, edition="2014"))


@pytest.mark.story("A89")
def test_edition_change_warns_about_picks(club, fighter, admin_connection, character):
    feature = OptionFeature.objects.create(club=club, character_class=fighter, name="Pick")
    character.rules_edition = "2014"
    character.save()
    CharacterChoice.objects.create(character=character, feature=feature, slot=0, skill="arcana")
    change, _ = changes.propose(
        admin_connection, UPDATE, {"feature_id": feature.pk, "edition": "2024"}
    )
    messages = get_kind(UPDATE).warnings(change)
    assert len(messages) == 1
    assert "1 character on 2014 rules picked this" in messages[0]
    CharacterChoice.objects.all().delete()
    assert get_kind(UPDATE).warnings(change) == []


def _old_style(change, key):
    for field in ("payload", "before", "applied"):
        data = dict(getattr(change, field) or {})
        data.pop(key, None)
        setattr(change, field, data)
    change.save()


@pytest.mark.story("A84")
def test_old_pending_create_approves(club, sub24, admin_connection):
    change, _ = changes.propose(admin_connection, CREATE, _sub_raw(sub24))
    _old_style(change, "edition")
    changes.approve(ProposedChange.objects.get(pk=change.pk), admin_connection.user)
    assert OptionFeature.objects.get(name="Trait").edition == "2024"


@pytest.mark.story("A84")
def test_old_pending_update_approves(club, fighter, admin_connection):
    feature = OptionFeature.objects.create(club=club, character_class=fighter, name="Old")
    change, _ = changes.propose(admin_connection, UPDATE, {"feature_id": feature.pk, "level": 4})
    _old_style(change, "edition")
    changes.approve(ProposedChange.objects.get(pk=change.pk), admin_connection.user)
    feature.refresh_from_db()
    assert feature.level == 4


@pytest.mark.story("A84")
def test_old_approved_changes_undo(club, fighter, admin_connection):
    created = _approve(admin_connection, CREATE, _raw(fighter, edition="2014"))
    _old_style(created, "edition")
    feature = OptionFeature.objects.get(name="Trait")
    other = OptionFeature.objects.create(club=club, character_class=fighter, name="Other")
    updated = _approve(admin_connection, UPDATE, {"feature_id": other.pk, "level": 5})
    _old_style(updated, "edition")
    changes.undo(ProposedChange.objects.get(pk=updated.pk), admin_connection.user)
    other.refresh_from_db()
    assert other.level == 1
    changes.undo(ProposedChange.objects.get(pk=created.pk), admin_connection.user)
    assert not OptionFeature.objects.filter(pk=feature.pk).exists()


@pytest.mark.story("A84")
def test_clean_nested_feature_without_source(club):
    fields = clean_nested_feature(club, None, {"name": "Rage"}, "2024")
    assert fields["edition"] == "2024"
    assert fields["name"] == "Rage"
    assert "source_id" not in fields
    with pytest.raises(ChangeInvalid) as exc:
        clean_nested_feature(club, None, {"name": "Rage", "edition": "2014"}, "2024")
    assert "edition" in exc.value.errors
    with pytest.raises(ChangeInvalid) as exc:
        clean_nested_feature(club, None, {"name": "Rage", "source_id": 3}, "2024")
    assert "unknown" in exc.value.errors
    with pytest.raises(ChangeInvalid) as exc:
        clean_nested_feature(club, None, {"name": "Rage", "class_role": "first"}, "2024")
    assert "class_role" in exc.value.errors
    ok = clean_nested_feature(
        club, None, {"name": "Rage", "class_role": "first"}, "2024", source_type="classes"
    )
    assert ok["class_role"] == "first"


@pytest.mark.story("A84")
def test_clean_nested_feature_with_source(club, sub24):
    OptionFeature.objects.create(club=club, subclass=sub24, name="Hit", edition="2024")
    assert clean_nested_feature(club, sub24, {"name": "Other"}, "2024")["edition"] == "2024"
    with pytest.raises(ChangeInvalid) as exc:
        clean_nested_feature(club, sub24, {"name": "hit"}, "2024")
    assert "for 2024 rules" in exc.value.errors["name"]


@pytest.mark.story("A84")
def test_mcp_tool_stores_edition(club, fighter, admin_token, call):
    err, _res = call(
        admin_token[1],
        "propose_option_feature",
        source_type="classes",
        source_id=fighter.pk,
        name="Trait",
        edition="2014",
    )
    assert not err
    assert ProposedChange.objects.get(kind=CREATE).payload["edition"] == "2014"
