"""A whole subclass set fits in one bundle, even at the pending cap."""

import pytest

from accounts.models import Membership
from agent_access.models import ProposedChange
from agent_access.services import changes as changes_service
from agent_access.services.changes import approve
from agent_access.tokens import create_token
from character_options.models import CharacterClass, FeatureOption, OptionFeature, Subclass

pytestmark = pytest.mark.django_db


@pytest.fixture
def admin(se_club, django_user_model):
    user = django_user_model.objects.create_user("set-admin@example.com")
    Membership.objects.create(user=user, club=se_club, is_club_admin=True, is_game_master=True)
    return user


@pytest.fixture
def conn_secret(admin, se_club):
    return create_token(admin, se_club, "Set agent")


@pytest.fixture
def klass(se_club):
    return CharacterClass.objects.create(club=se_club, name="Warden", edition="2024")


def _fill_cap(connection, klass):
    for i in range(20):
        changes_service.propose(
            connection,
            "option_feature_create",
            {
                "source_type": "classes",
                "source_id": klass.pk,
                "name": f"Filler {i}",
                "level": 1,
                "description": "Text.",
            },
        )


def _subclass(name, class_id):
    feats = [{"name": f"{name} {i}", "level": 3 + i, "description": "Text."} for i in range(3)]
    feats[0].update(
        choice_kind="option",
        choice_count=1,
        options=[{"name": f"{name} A", "description": "A."}, {"name": f"{name} B"}],
    )
    return {
        "kind": "subclass_create",
        "class_id": class_id,
        "name": name,
        "edition": "2024",
        "features": feats,
    }


@pytest.mark.story("A87")
def test_bundle_of_subclasses_passes_at_pending_cap(call, conn_secret, admin, klass):
    connection, secret = conn_secret
    _fill_cap(connection, klass)
    assert (
        ProposedChange.objects.filter(connection=connection, kind="option_feature_create").count()
        == 20
    )
    names = ["Hunter", "Keeper", "Seer"]
    is_error, result = call(
        secret, "propose_bundle", name="Set", subclasses=[_subclass(n, klass.pk) for n in names]
    )
    assert not is_error, result
    parent = ProposedChange.objects.get(pk=result["structuredContent"]["proposed_change_id"])
    approve(parent, admin)
    subs = Subclass.objects.filter(character_class=klass)
    assert sorted(s.name for s in subs) == names
    for sub in subs:
        assert sub.features.count() == 3
    assert FeatureOption.objects.filter(feature__in=OptionFeature.objects.all()).count() == 6


@pytest.mark.story("A87")
def test_cap_refusal_names_propose_bundle(call, conn_secret, klass):
    connection, secret = conn_secret
    _fill_cap(connection, klass)
    is_error, result = call(
        secret,
        "propose_option_feature",
        source_type="classes",
        source_id=klass.pk,
        name="One more",
        level=1,
        description="Text.",
    )
    assert is_error
    assert "propose_bundle" in result["content"][0]["text"]
    assert "20" in result["content"][0]["text"]


@pytest.mark.story("A87")
def test_describe_texts_name_whole_subclass_path(describe_via_mcp, conn_secret):
    _, secret = conn_secret
    _, data = describe_via_mcp(secret, topic="bundles")
    for word in ("subclasses", "feats", "features", "spells"):
        assert word in data["bundle_rule"]
    _, data = describe_via_mcp(secret, topic="character_build")
    build = data["character_build_rule"]
    assert "propose_bundle" in build and "propose_subclass" in build
