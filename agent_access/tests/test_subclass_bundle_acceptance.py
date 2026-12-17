"""Epic acceptance: a bundle adds subclasses by edition with all their features."""

from types import SimpleNamespace

import pytest

from accounts.models import Membership
from agent_access.change_kinds.bundle import flat_to_children, propose_bundle
from agent_access.mcp.tools_describe import describe_mcp
from agent_access.services.changes import approve
from agent_access.tokens import create_token
from character_build import build
from character_options.models import CharacterClass, OptionFeature, Subclass
from player_characters.models import Character

pytestmark = pytest.mark.django_db


@pytest.fixture
def admin(se_club, django_user_model):
    user = django_user_model.objects.create_user("acc-admin@example.com")
    Membership.objects.create(user=user, club=se_club, is_club_admin=True, is_game_master=True)
    return user


@pytest.fixture
def connection(admin, se_club):
    return create_token(admin, se_club, "Acceptance agent")[0]


def _subclass(name, class_id, edition, count=3):
    return {
        "kind": "subclass_create",
        "class_id": class_id,
        "name": name,
        "edition": edition,
        "features": [
            {"name": f"{name} {i}", "level": 3 + i, "description": "Text."} for i in range(count)
        ],
    }


def _bundle(connection, subclasses):
    parent, _ = propose_bundle(connection, flat_to_children({"subclasses": subclasses}))
    return parent


@pytest.mark.story("A87")
def test_one_bundle_adds_four_subclasses_with_all_features(connection, admin, se_club):
    klass = CharacterClass.objects.create(club=se_club, name="Warden", edition="2024")
    names = ["Hunter", "Keeper", "Seer", "Smith"]
    parent = _bundle(connection, [_subclass(n, klass.pk, "2024") for n in names])
    assert not Subclass.objects.filter(character_class=klass).exists()
    approve(parent, admin)
    subs = Subclass.objects.filter(character_class=klass)
    assert sorted(s.name for s in subs) == names
    for sub in subs:
        assert sub.edition == "2024"
        assert sub.features.count() == 3
        assert {f.edition for f in sub.features.all()} == {"2024"}


@pytest.mark.story("A86")
def test_bundle_with_a_bad_feature_is_refused_whole(connection, se_club):
    from agent_access.change_kinds import ChangeInvalid

    klass = CharacterClass.objects.create(club=se_club, name="Warden")
    good = _subclass("Good", klass.pk, "2024")
    bad = _subclass("Bad", klass.pk, "2024")
    bad["features"][1]["level"] = 99
    with pytest.raises(ChangeInvalid):
        _bundle(connection, [good, bad])
    assert not Subclass.objects.filter(character_class=klass).exists()


@pytest.mark.story("A84")
def test_two_editions_of_one_subclass_side_by_side(connection, admin, se_club):
    klass = CharacterClass.objects.create(club=se_club, name="Warden")
    OptionFeature.objects.create(
        club=se_club, character_class=klass, name="Path", level=3, choice_kind="subclass"
    )
    parent = _bundle(
        connection,
        [
            _subclass("Eldritch Knight", klass.pk, "2014", count=2),
            _subclass("Eldritch Knight", klass.pk, "2024", count=4),
        ],
    )
    approve(parent, admin)
    old = Subclass.objects.get(character_class=klass, edition="2014")
    new = Subclass.objects.get(character_class=klass, edition="2024")
    assert (old.features.count(), new.features.count()) == (2, 4)
    owner = Membership.objects.get(user=admin, club=se_club)
    for edition, expected in (("2014", old), ("2024", new)):
        hero = Character.objects.create(
            club=se_club,
            owner=owner,
            name=f"Hero {edition}",
            class_option=klass,
            level=4,
            rules_edition=edition,
        )
        state = build.load_build(hero)
        assert [s.pk for s in state.subclasses[klass.pk]] == [expected.pk]


@pytest.mark.story("A86")
def test_describe_states_edition_rule_and_features_limit(se_club):
    out = describe_mcp(SimpleNamespace(club=se_club), topic="character_build")
    assert "An agent sets edition 2014, 2024 or both" in out["character_build_rule"]
    tool = next(t for t in out["tools"] if t["name"] == "propose_subclass")
    field = next(f for f in tool["fields"] if f["name"] == "features")
    assert field["limit"] == {"key": "max_subclass_features", "value": 30}
