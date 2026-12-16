"""Bundles that carry new character options with their starting equipment (A71)."""

import pytest
from django.urls import reverse

from accounts.models import Membership
from agent_access.change_kinds import ChangeInvalid, ChangeNotApplicable
from agent_access.change_kinds.bundle import (
    approve_child,
    flat_to_children,
    propose_bundle,
    update_bundle_children,
    validate,
)
from agent_access.services.changes import approve, undo
from agent_access.services.validate import validate_proposal
from agent_access.tokens import create_token
from character_options.models import Background, CharacterClass, OptionFeature
from starting_equipment.models import (
    StartingEquipmentBackgroundEntry,
    StartingEquipmentClassEntry,
)

pytestmark = [pytest.mark.django_db, pytest.mark.story("A71")]

BG = {"kind": "character_option_create", "temp_id": "$lamp", "option_type": "backgrounds"}
CLS = {"kind": "character_option_create", "temp_id": "$way", "option_type": "classes"}


@pytest.fixture
def admin(se_club, django_user_model):
    user = django_user_model.objects.create_user("opt-admin@example.com")
    Membership.objects.create(user=user, club=se_club, is_club_admin=True, is_game_master=True)
    return user


@pytest.fixture
def admin_connection(admin, se_club):
    return create_token(admin, se_club, "Admin agent")[0]


def bg_entry(name="Lamplighter", sword=None):
    return {
        "kind": "starting_background_entry",
        "background": name,
        "coins_cp": 50,
        "lines": [{"item_id": sword.pk, "quantity": 1}] if sword else [],
    }


def cls_entry(name="Wayfarer", sword=None):
    return {
        "kind": "starting_class_entry",
        "class_name": name,
        "min_level": 1,
        "max_level": 20,
        "coins_cp": 0,
        "lines": [{"item_id": sword.pk, "quantity": 1}] if sword else [],
    }


def make(connection, **flat):
    children = flat_to_children(flat)
    change, _ = propose_bundle(connection, children)
    return change


def test_background_and_entry_validate_approve_undo(
    admin_connection, admin, se_club, se_active_template, se_item_sword, client
):
    flat = {
        "character_options": [{**BG, "name": "Lamplighter"}],
        "starting_entries": [bg_entry(sword=se_item_sword)],
    }
    cleaned = validate(se_club, flat)
    assert [c["temp_id"] for c in cleaned["children"]] == ["$lamp", "$starting1"]
    assert not Background.objects.filter(club=se_club, name="Lamplighter").exists()

    parent = make(admin_connection, **flat)
    client.force_login(admin)
    page = client.get(reverse("agent_access:bundle_detail", args=[se_club.slug, parent.pk]))
    assert page.status_code == 200
    assert b"Lamplighter" in page.content

    approve(parent, admin)
    bg = Background.objects.get(club=se_club, name="Lamplighter")
    assert StartingEquipmentBackgroundEntry.objects.filter(background_option=bg).exists()

    undo(parent, admin)
    assert not Background.objects.filter(club=se_club, name="Lamplighter").exists()
    assert not StartingEquipmentBackgroundEntry.objects.filter(
        background_option__name="Lamplighter"
    ).exists()


def test_class_and_entry_approve_and_undo(
    admin_connection, admin, se_club, se_active_template, se_item_sword
):
    parent = make(
        admin_connection,
        character_options=[{**CLS, "name": "Wayfarer"}],
        starting_entries=[cls_entry(sword=se_item_sword)],
    )
    approve(parent, admin)
    assert StartingEquipmentClassEntry.objects.filter(class_option__name="Wayfarer").exists()
    assert OptionFeature.objects.filter(
        character_class__name="Wayfarer", name="Wayfarer Subclass", choice_kind="subclass", level=3
    ).exists()
    undo(parent, admin)
    assert not CharacterClass.objects.filter(club=se_club, name="Wayfarer").exists()
    assert not StartingEquipmentClassEntry.objects.filter(class_option__name="Wayfarer").exists()
    assert not OptionFeature.objects.filter(name="Wayfarer Subclass").exists()


def test_entry_alone_waits_for_option(admin_connection, admin, se_active_template, se_item_sword):
    parent = make(
        admin_connection,
        character_options=[{**BG, "name": "Lamplighter"}],
        starting_entries=[bg_entry(sword=se_item_sword)],
    )
    entry = parent.children.get(temp_id="$starting1")
    with pytest.raises(
        ChangeNotApplicable, match=r"Waiting for: Add character option: Lamplighter"
    ):
        approve_child(entry, admin)


def test_duplicate_names_list_every_problem(se_club, se_active_template):
    flat = {
        "character_options": [
            {**BG, "name": "Acolyte"},
            {**BG, "temp_id": "$one", "name": "Lamplighter"},
            {**BG, "temp_id": "$two", "name": "lamplighter"},
            {**CLS, "name": ""},
        ],
    }
    with pytest.raises(ChangeInvalid) as exc:
        validate(se_club, flat)
    ids = {key.split(".")[0] for key in exc.value.errors}
    assert ids == {"$lamp", "$two", "$way"}


def test_failed_option_skips_entry_but_lists_other_problems(
    se_club, se_active_template, se_item_sword
):
    flat = {
        "character_options": [{**BG, "name": "Acolyte"}],
        "starting_entries": [
            bg_entry("Acolyte", se_item_sword),
            cls_entry("Nobody", se_item_sword),
        ],
    }
    with pytest.raises(ChangeInvalid) as exc:
        validate(se_club, flat)
    assert set(exc.value.errors) == {"$lamp.name", "$starting2"}


def test_game_master_connection_is_refused(se_connection, se_club):
    flat = {"character_options": [{**BG, "name": "Lamplighter"}]}
    with pytest.raises(ChangeInvalid, match="club admin"):
        propose_bundle(se_connection, flat_to_children(flat))
    result = validate_proposal(se_connection, "bundle", flat)
    assert not result["valid"]
    assert any("club admin" in e for e in result["errors"])


def test_partly_approved_bundle_still_updates(
    admin_connection, admin, se_club, se_active_template, se_item_sword
):
    flat = {
        "character_options": [{**BG, "name": "Lamplighter"}],
        "starting_entries": [bg_entry(sword=se_item_sword)],
    }
    parent = make(admin_connection, **flat)
    approve_child(parent.children.get(temp_id="$lamp"), admin)
    raw = {"children": flat_to_children(flat)}
    result = update_bundle_children(admin_connection, parent, raw, None)
    assert not result.changed

    changed = {**flat, "character_options": [{**BG, "name": "Keeper"}]}
    with pytest.raises(Exception, match="cannot be changed"):
        update_bundle_children(
            admin_connection, parent, {"children": flat_to_children(changed)}, None
        )


def test_flat_kind_is_required(se_club):
    with pytest.raises(ChangeInvalid, match="kind is required"):
        flat_to_children({"character_options": [{"name": "Lamplighter"}]})
    with pytest.raises(ChangeInvalid, match="not a character option kind"):
        flat_to_children({"character_options": [{"kind": "item_create", "name": "x"}]})
