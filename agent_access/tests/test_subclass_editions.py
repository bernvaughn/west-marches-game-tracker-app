"""Agents set a subclass's edition and send its features with it (A84, A85, A86, A89)."""

import pytest

from accounts.models import Membership, User
from agent_access.change_kinds import ChangeInvalid, ChangeNotUndoable
from agent_access.change_kinds import get as get_kind
from agent_access.services import changes
from agent_access.tokens import create_token
from character_build.models import CharacterChoice
from character_options.models import CharacterClass, OptionFeature, Subclass
from player_characters.models import Character

pytestmark = pytest.mark.django_db

CREATE = "subclass_create"
UPDATE = "subclass_update"


@pytest.fixture
def admin_user(club):
    user = User.objects.create_user("ed-admin@example.com", password="pw", display_name="Ed")
    Membership.objects.create(user=user, club=club, is_game_master=True, is_club_admin=True)
    return user


@pytest.fixture
def admin_connection(admin_user, club):
    return create_token(admin_user, club, "Ed agent")[0]


@pytest.fixture
def fighter(club):
    return CharacterClass.objects.create(club=club, name="Fighter")


def make_character(club, user, klass, edition="2024"):
    owner = Membership.objects.get(user=user, club=club)
    return Character.objects.create(
        club=club, owner=owner, name="Hero", class_option=klass, level=4, rules_edition=edition
    )


def _errors(club, kind, raw):
    with pytest.raises(ChangeInvalid) as exc:
        get_kind(kind).validate(club, raw)
    return exc.value.errors


def _approved(connection, user, kind, raw):
    change, _ = changes.propose(connection, kind, raw)
    return changes.approve(change, user)


def _feature(name="Strike", **extra):
    return {"name": name, "level": 3, "description": "Text.", **extra}


@pytest.mark.story("A84")
@pytest.mark.parametrize(
    ("given", "stored"), [("2014", "2014"), ("2024", "2024"), ("both", ""), (None, "")]
)
def test_create_takes_edition(club, fighter, admin_connection, admin_user, given, stored):
    raw = {"class_id": fighter.pk, "name": "Knight"}
    if given is not None:
        raw["edition"] = given
    change = _approved(admin_connection, admin_user, CREATE, raw)
    assert Subclass.objects.get(pk=change.applied["subclass_id"]).edition == stored


@pytest.mark.story("A84")
def test_bad_edition_and_uncovered_edition_refused(club, fighter):
    raw = {"class_id": fighter.pk, "name": "Knight"}
    assert "2014, 2024 or both" in _errors(club, CREATE, {**raw, "edition": "1e"})["edition"]
    new = CharacterClass.objects.create(club=club, name="Warden", edition="2024")
    errors = _errors(club, CREATE, {"class_id": new.pk, "name": "K", "edition": "2014"})
    assert "must be for 2024" in errors["edition"]


@pytest.mark.story("A85")
def test_names_clash_only_within_an_edition(club, fighter):
    Subclass.objects.create(club=club, character_class=fighter, name="Knight", edition="2014")
    kind = get_kind(CREATE)
    cleaned = kind.validate(club, {"class_id": fighter.pk, "name": "knight", "edition": "2024"})
    assert cleaned["edition"] == "2024"
    for edition in ("2014", "both"):
        raw = {"class_id": fighter.pk, "name": "Knight", "edition": edition}
        assert "already exists in this class" in _errors(club, CREATE, raw)["name"]


@pytest.mark.story("A85")
def test_update_edition_clash_refused(club, fighter):
    Subclass.objects.create(club=club, character_class=fighter, name="Knight", edition="2024")
    other = Subclass.objects.create(
        club=club, character_class=fighter, name="Knight", edition="2014"
    )
    errors = _errors(club, UPDATE, {"subclass_id": other.pk, "edition": "both"})
    assert "already exists" in errors["name"]


@pytest.mark.story("A86")
def test_features_limit_and_all_errors_reported(club, fighter):
    many = [_feature(f"F{i}") for i in range(31)]
    errors = _errors(club, CREATE, {"class_id": fighter.pk, "name": "K", "features": many})
    assert "at most 30" in errors["features"]
    bad = [_feature("Good"), _feature("", level=99), _feature("Bad", level="x")]
    errors = _errors(club, CREATE, {"class_id": fighter.pk, "name": "K", "features": bad})
    assert any(k.startswith("features[1].") for k in errors)
    assert any(k.startswith("features[2].") for k in errors)
    assert not any(k.startswith("features[0].") for k in errors)


@pytest.mark.story("A86")
def test_duplicate_feature_in_list_and_edition_rules(club, fighter):
    raw = {"class_id": fighter.pk, "name": "K", "edition": "2024"}
    dup = [_feature("Strike"), _feature("strike")]
    assert "features[1].name" in _errors(club, CREATE, {**raw, "features": dup})
    both = [_feature("Strike", edition="both")]
    assert "features[0].edition" in _errors(club, CREATE, {**raw, "features": both})
    cleaned = get_kind(CREATE).validate(club, {**raw, "features": [_feature("Strike")]})
    assert cleaned["features"][0]["edition"] == "2024"


@pytest.mark.story("A86")
def test_apply_creates_subclass_and_features_then_undo(club, fighter, admin_connection, admin_user):
    raw = {
        "class_id": fighter.pk,
        "name": "Knight",
        "edition": "2024",
        "features": [_feature("Strike"), _feature("Guard", level=7)],
    }
    change = _approved(admin_connection, admin_user, CREATE, raw)
    sub = Subclass.objects.get(pk=change.applied["subclass_id"])
    assert set(sub.features.values_list("name", "edition")) == {
        ("Strike", "2024"),
        ("Guard", "2024"),
    }
    assert len(change.applied["features"]) == 2
    changes.undo(change, admin_user)
    assert not Subclass.objects.filter(pk=sub.pk).exists()
    assert not OptionFeature.objects.filter(name__in=["Strike", "Guard"]).exists()


@pytest.mark.story("A86")
def test_undo_refused_when_picked_or_feature_added(club, fighter, admin_connection, admin_user):
    raw = {"class_id": fighter.pk, "name": "Knight", "features": [_feature("Strike")]}
    change = _approved(admin_connection, admin_user, CREATE, raw)
    sub = Subclass.objects.get(pk=change.applied["subclass_id"])
    extra = OptionFeature.objects.create(club=club, subclass=sub, name="Later", level=5)
    with pytest.raises(ChangeNotUndoable, match="did not add"):
        changes.undo(change, admin_user)
    extra.delete()
    feature = sub.features.get(name="Strike")
    slot = OptionFeature.objects.create(
        club=club, character_class=fighter, name="Pick", choice_kind="feat"
    )
    character = make_character(club, admin_user, fighter)
    CharacterChoice.objects.create(character=character, feature=slot, slot=0, subclass=sub)
    assert feature.pk
    with pytest.raises(ChangeNotUndoable, match="picked"):
        changes.undo(change, admin_user)
    assert Subclass.objects.filter(pk=sub.pk).exists()


@pytest.mark.story("A86")
def test_update_edition_refused_when_a_feature_is_uncovered(club, fighter):
    sub = Subclass.objects.create(club=club, character_class=fighter, name="Knight")
    OptionFeature.objects.create(club=club, subclass=sub, name="Old", level=3, edition="2014")
    errors = _errors(club, UPDATE, {"subclass_id": sub.pk, "edition": "2024"})
    assert "Old" in errors["edition"]


@pytest.mark.story("A89")
def test_update_warns_about_hidden_picks(club, fighter, admin_connection, admin_user):
    sub = Subclass.objects.create(club=club, character_class=fighter, name="Knight")
    slot = OptionFeature.objects.create(
        club=club, character_class=fighter, name="Pick", choice_kind="subclass"
    )
    character = make_character(club, admin_user, fighter, edition="2014")
    CharacterChoice.objects.create(character=character, feature=slot, slot=0, subclass=sub)
    change, _ = changes.propose(
        admin_connection, UPDATE, {"subclass_id": sub.pk, "edition": "2024"}
    )
    assert get_kind(UPDATE).warnings(change) == [
        "1 character on 2014 rules picked this. They keep it, "
        "but new 2014 characters will not see it."
    ]


@pytest.mark.story("A85")
def test_pending_clash_at_propose_and_update_pending(club, fighter, admin_connection):
    raw = {"class_id": fighter.pk, "name": "Knight", "edition": "2024"}
    first, _ = changes.propose(admin_connection, CREATE, raw)
    other = {**raw, "edition": "2014"}
    second, _ = changes.propose(admin_connection, CREATE, other)
    with pytest.raises(ChangeInvalid, match="pending proposal already adds"):
        changes.propose(admin_connection, CREATE, {**raw, "edition": "both"})
    hook = get_kind(CREATE).pending_clash
    assert hook(club, first.payload, {first.pk}) == {}
    assert "pending proposal" in hook(club, {**raw, "edition": ""}, {first.pk})["name"]
    assert second.pk


@pytest.mark.story("A84")
def test_old_stored_changes_still_approve_and_undo(club, fighter, admin_connection, admin_user):
    change, _ = changes.propose(admin_connection, CREATE, {"class_id": fighter.pk, "name": "Old"})
    change.payload = {"class_id": fighter.pk, "name": "Old"}
    change.save()
    changes.approve(change, admin_user)
    change.refresh_from_db()
    sub = Subclass.objects.get(name="Old")
    change.applied = {k: v for k, v in change.applied.items() if k not in ("edition", "features")}
    change.save()
    changes.undo(change, admin_user)
    assert not Subclass.objects.filter(pk=sub.pk).exists()

    sub = Subclass.objects.create(club=club, character_class=fighter, name="Plain")
    upd, _ = changes.propose(admin_connection, UPDATE, {"subclass_id": sub.pk, "name": "Renamed"})
    upd.before = {k: v for k, v in upd.before.items() if k != "edition"}
    upd.save()
    changes.approve(upd, admin_user)
    upd.refresh_from_db()
    upd.applied = {k: v for k, v in upd.applied.items() if k != "edition"}
    upd.save()
    changes.undo(upd, admin_user)
    sub.refresh_from_db()
    assert sub.name == "Plain"
