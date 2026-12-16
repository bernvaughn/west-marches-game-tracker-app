"""A bundle holds subclasses, feats and features (A87)."""

import dataclasses
from types import SimpleNamespace

import pytest

from accounts.models import Membership
from agent_access import change_kinds
from agent_access.change_kinds import ChangeInvalid, ChangeNotUndoable
from agent_access.change_kinds.bundle import (
    approve_child,
    flat_to_children,
    propose_bundle,
    update_bundle_children,
    validate,
)
from agent_access.mcp.tools_bundles import propose_bundle as propose_bundle_tool
from agent_access.models import ProposedChange
from agent_access.services.changes import approve, undo
from agent_access.services.pending_update import PendingUpdateError
from agent_access.tokens import create_token
from character_options.models import CharacterClass, Feat, OptionFeature, Subclass

pytestmark = [pytest.mark.django_db, pytest.mark.story("A87")]

CLS = {"kind": "character_option_create", "temp_id": "$way", "option_type": "classes"}


@pytest.fixture
def admin(se_club, django_user_model):
    user = django_user_model.objects.create_user("sub-admin@example.com")
    Membership.objects.create(user=user, club=se_club, is_club_admin=True, is_game_master=True)
    return user


@pytest.fixture
def admin_connection(admin, se_club):
    return create_token(admin, se_club, "Admin agent")[0]


def feature(temp_id, ref, name, source_type="subclasses"):
    return {
        "kind": "option_feature_create",
        "temp_id": temp_id,
        "source_type": source_type,
        "source_ref": ref,
        "name": name,
        "level": 3,
        "description": "Text.",
    }


def full_flat():
    return {
        "character_options": [{**CLS, "name": "Wayfarer"}],
        "subclasses": [
            {"kind": "subclass_create", "temp_id": "$knight", "class_ref": "$way", "name": "Knight"}
        ],
        "feats": [{"kind": "feat_create", "name": "Lucky Step"}],
        "features": [
            feature("$f1", "$knight", "Knight Rush"),
            feature("$f2", "$knight", "Knight Guard"),
            feature("$f3", "$way", "Wayfinding", source_type="classes"),
        ],
    }


def make(connection, **flat):
    change, _ = propose_bundle(connection, flat_to_children(flat))
    return change


def test_full_bundle_validates_stores_refs_and_approves_once(admin_connection, admin, se_club):
    cleaned = validate(se_club, full_flat())
    by_temp = {c["temp_id"]: c["payload"] for c in cleaned["children"]}
    assert by_temp["$knight"]["class_ref"] == "$way"
    assert by_temp["$f1"]["source_ref"] == "$knight"
    assert "source_id" not in by_temp["$f1"]
    assert not Subclass.objects.filter(name="Knight").exists()

    parent = make(admin_connection, **full_flat())
    assert parent.children.get(temp_id="$f3").payload["source_ref"] == "$way"
    approve(parent, admin)

    klass = CharacterClass.objects.get(club=se_club, name="Wayfarer")
    sub = Subclass.objects.get(name="Knight")
    assert sub.character_class_id == klass.pk
    assert OptionFeature.objects.filter(subclass=sub).count() == 2
    assert OptionFeature.objects.filter(character_class=klass, name="Wayfinding").exists()
    assert Feat.objects.filter(club=se_club, name="Lucky Step").exists()


def test_propose_bundle_tool_takes_flat_keys(admin_connection, admin, se_club):
    mcp_ctx = SimpleNamespace(request_context=SimpleNamespace(request=None))
    result = propose_bundle_tool(
        SimpleNamespace(connection=admin_connection), mcp_ctx, **full_flat()
    )
    assert [c["temp_id"] for c in result["children"]] == [
        "$way",
        "$knight",
        "$feat1",
        "$f1",
        "$f2",
        "$f3",
    ]


def test_flat_key_defaults_and_wrong_kind(se_club):
    children = flat_to_children(
        {"subclasses": [{"kind": "subclass_create", "class_id": 1, "name": "A"}]}
    )
    assert children[0]["temp_id"] == "$subclass1"
    with pytest.raises(ChangeInvalid, match="not allowed here"):
        flat_to_children({"feats": [{"kind": "subclass_create"}]})
    with pytest.raises(ChangeInvalid, match="must be a list"):
        flat_to_children({"features": {}})


def test_feature_on_refused_subclass_is_refused_too(se_club):
    flat = full_flat()
    flat["subclasses"][0]["name"] = ""
    with pytest.raises(ChangeInvalid) as exc:
        validate(se_club, flat)
    assert {key.split(".")[0] for key in exc.value.errors} == {"$knight"}


def test_wrong_source_type_for_ref_is_refused(se_club):
    flat = full_flat()
    flat["features"] = [feature("$f1", "$knight", "Knight Rush", source_type="classes")]
    with pytest.raises(ChangeInvalid, match=r"\$knight is a subclass, not a class"):
        validate(se_club, flat)
    flat["features"] = [feature("$f1", "$knight", "Knight Rush", source_type="species")]
    with pytest.raises(ChangeInvalid, match="needs source_type subclasses or classes"):
        validate(se_club, flat)


def test_id_and_ref_together_and_forward_ref_are_refused(se_club):
    flat = full_flat()
    flat["subclasses"][0]["class_id"] = 1
    with pytest.raises(ChangeInvalid, match="Both class_id and class_ref"):
        validate(se_club, flat)
    flat = full_flat()
    flat["features"][0]["source_id"] = 1
    with pytest.raises(ChangeInvalid, match="Both source_id and source_ref"):
        validate(se_club, flat)
    flat = full_flat()
    flat["character_options"], flat["features"] = [], [feature("$f1", "$knight", "Rush")]
    flat["subclasses"] = [
        {"kind": "subclass_create", "temp_id": "$knight", "class_ref": "$way", "name": "K"}
    ]
    with pytest.raises(ChangeInvalid, match="Unknown temp id"):
        validate(se_club, flat)


def test_undo_removes_features_then_subclass(admin_connection, admin, se_club):
    parent = make(admin_connection, **full_flat())
    approve(parent, admin)
    undo(parent, admin)
    assert not Subclass.objects.filter(name="Knight").exists()
    assert not OptionFeature.objects.filter(name__in=["Knight Rush", "Wayfinding"]).exists()
    assert not CharacterClass.objects.filter(club=se_club, name="Wayfarer").exists()
    assert not Feat.objects.filter(club=se_club, name="Lucky Step").exists()


def test_undo_refused_when_a_character_picked_one(admin_connection, admin, se_club, monkeypatch):
    parent = make(admin_connection, **full_flat())
    approve(parent, admin)
    monkeypatch.setattr("character_options.services.pick_usage", lambda obj: (1, 0))
    with pytest.raises(ChangeNotUndoable):
        undo(parent, admin)
    parent.refresh_from_db()
    assert parent.status == ProposedChange.Status.APPROVED
    assert Subclass.objects.filter(name="Knight").exists()


def test_old_bundles_still_approve_and_undo(admin_connection, admin, se_club, se_item_sword):
    children = [
        {"temp_id": "$way", "kind": "character_option_create", "payload": {**CLS, "name": "Old"}},
    ]
    children[0]["payload"].pop("kind")
    children[0]["payload"].pop("temp_id")
    children.append({"temp_id": "$sword", "kind": "item_create", "payload": {"name": "Old Blade"}})
    parent, _ = propose_bundle(admin_connection, children)
    approve(parent, admin)
    assert CharacterClass.objects.filter(club=se_club, name="Old").exists()
    undo(parent, admin)
    assert not CharacterClass.objects.filter(club=se_club, name="Old").exists()


def test_update_kinds_validate_approve_and_undo(admin_connection, admin, se_club):
    klass = CharacterClass.objects.filter(club=se_club).first() or CharacterClass.objects.create(
        club=se_club, name="Base"
    )
    sub = Subclass.objects.create(club=se_club, character_class=klass, name="Old Sub")
    feat = Feat.objects.create(club=se_club, name="Old Feat", sort_order=1)
    feat_row = OptionFeature.objects.create(
        club=se_club, character_class=klass, name="Old Feature", level=2
    )
    parent = make(
        admin_connection,
        subclasses=[{"kind": "subclass_update", "subclass_id": sub.pk, "name": "New Sub"}],
        feats=[{"kind": "feat_update", "feat_id": feat.pk, "name": "New Feat"}],
        features=[
            {"kind": "option_feature_update", "feature_id": feat_row.pk, "name": "New Feature"}
        ],
    )
    approve(parent, admin)
    sub.refresh_from_db()
    assert sub.name == "New Sub"
    undo(parent, admin)
    sub.refresh_from_db()
    assert sub.name == "Old Sub"


def _fake_clash(club, cleaned, exclude_ids):
    if cleaned.get("name") == "Clashing" and exclude_ids is not None:
        return {"name": "Another proposal already adds this name."}
    return {}


@pytest.fixture
def fake_feat_clash(monkeypatch):
    kind = change_kinds.get("feat_create")
    monkeypatch.setitem(
        change_kinds._KINDS, "feat_create", dataclasses.replace(kind, pending_clash=_fake_clash)
    )


def test_pending_clash_refused_at_propose(admin_connection, fake_feat_clash):
    with pytest.raises(ChangeInvalid, match=r"\$feat1: Another proposal"):
        make(admin_connection, feats=[{"kind": "feat_create", "name": "Clashing"}])


def test_pending_clash_refused_at_update_and_own_children_excluded(
    admin_connection, fake_feat_clash
):
    parent = make(admin_connection, feats=[{"kind": "feat_create", "name": "Fine"}])
    same = {"children": flat_to_children({"feats": [{"kind": "feat_create", "name": "Fine"}]})}
    assert update_bundle_children(admin_connection, parent, same, None).changed is False
    bad = {
        "children": flat_to_children(
            {"feats": [{"kind": "feat_create", "name": "Clashing"}]},
        )
    }
    with pytest.raises(PendingUpdateError, match=r"\$feat1: Another proposal"):
        update_bundle_children(admin_connection, parent, bad, None)


def test_update_adds_feature_child_to_pending_bundle(admin_connection, se_club):
    parent = make(
        admin_connection,
        character_options=[{**CLS, "name": "Wayfarer"}],
        subclasses=[
            {"kind": "subclass_create", "temp_id": "$knight", "class_ref": "$way", "name": "K"}
        ],
    )
    flat = {
        "character_options": [{**CLS, "name": "Wayfarer"}],
        "subclasses": [
            {"kind": "subclass_create", "temp_id": "$knight", "class_ref": "$way", "name": "K"}
        ],
        "features": [feature("$f1", "$knight", "Rush")],
    }
    result = update_bundle_children(
        admin_connection, parent, {"children": flat_to_children(flat)}, None
    )
    assert result.added == ["$f1"]
    assert parent.children.get(temp_id="$f1").payload["source_ref"] == "$knight"


def test_update_after_approving_class_child_adds_subclass_with_ref(
    admin_connection, admin, se_club
):
    feats = [{"kind": "feat_create", "name": "Lucky Step"}]
    parent = make(admin_connection, character_options=[{**CLS, "name": "Wayfarer"}], feats=feats)
    approve_child(parent.children.get(temp_id="$way"), admin)
    flat = {
        "character_options": [{**CLS, "name": "Wayfarer"}],
        "feats": feats,
        "subclasses": [
            {"kind": "subclass_create", "temp_id": "$knight", "class_ref": "$way", "name": "K"}
        ],
        "features": [feature("$f1", "$knight", "Rush")],
    }
    result = update_bundle_children(
        admin_connection, parent, {"children": flat_to_children(flat)}, None
    )
    assert result.added == ["$f1", "$knight"]
    approve(parent, admin)
    klass = CharacterClass.objects.get(club=se_club, name="Wayfarer")
    assert Subclass.objects.get(name="K").character_class_id == klass.pk
