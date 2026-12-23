import pytest
from django.urls import reverse

from accounts.models import Membership
from agent_access.change_kinds import ChangeInvalid, ChangeNotApplicable, ChangeNotUndoable
from agent_access.change_kinds.bundle import approve_child, validate
from agent_access.models import ProposedChange
from agent_access.services.changes import approve, undo
from agent_access.tokens import create_token
from items.models import Item
from starting_equipment.models import (
    MagicEntitlement,
    StartingEquipmentBackgroundEntry,
    StartingEquipmentClassEntry,
    StartingEquipmentLevelCoins,
)

pytestmark = pytest.mark.django_db

GEAR = {"temp_id": "$gear", "name": "Bundle gear", "value_cp": 10}
BAG = {
    "temp_id": "$bag",
    "name": "Bundle coin bag",
    "is_container": True,
    "coins_min_cp": 100,
    "coins_max_cp": 500,
}
BAND = {"min_level": 2, "max_level": 4}
GRANT = {"kind": "starting_level_grant", **BAND, "coins_cp": 100}
MAGIC = {
    "kind": "starting_magic_entitlement",
    **BAND,
    "rarities": [{"rarity": "common", "count": 1}],
}


@pytest.fixture
def mcp(call, se_club, se_connection):
    _, secret = create_token(se_connection.user, se_club, "Starting bundles")
    return lambda tool, **args: call(secret, tool, **args)


@pytest.fixture
def admin(se_club, django_user_model):
    user = django_user_model.objects.create_user("bundle-admin@example.com")
    Membership.objects.create(user=user, club=se_club, is_club_admin=True)
    return user


def class_entry(**kwargs):
    return {
        "kind": "starting_class_entry",
        "class_name": "Fighter",
        **BAND,
        "coins_cp": 0,
        "lines": [{"item_ref": "$gear", "quantity": 1}],
        **kwargs,
    }


def propose(mcp, **args):
    error, result = mcp("propose_bundle", **args)
    assert not error, result
    return ProposedChange.objects.get(pk=result["structuredContent"]["proposed_change_id"])


@pytest.mark.story("A20")
@pytest.mark.story("A51")
def test_mixed_bundle_lifecycle(
    mcp, client, admin, se_club, se_active_template, se_inactive_template
):
    active, other = se_active_template, se_inactive_template
    args = {
        "items": [GEAR, BAG],
        "starting_entries": [
            class_entry(),
            {
                "kind": "starting_background_entry",
                "template": other.name.lower(),
                "background": "Acolyte",
                "coins_cp": 25,
                "lines": [{"item_ref": "$gear", "quantity": 2}],
            },
            {**GRANT, "coins_cp": 0, "item_ref": "$bag"},
            MAGIC,
            {**GRANT, "template": other.name},
        ],
    }

    error, result = mcp("validate", kind="bundle", payload=args)
    assert not error
    data = result["structuredContent"]
    assert data["valid"], data
    assert not ProposedChange.objects.exists()
    assert not Item.objects.for_club(se_club).exists()
    assert not StartingEquipmentClassEntry.objects.exists()
    assert not StartingEquipmentLevelCoins.objects.exists()
    assert active.name in str(data["diff"])

    parent = propose(mcp, **args)
    assert list(parent.children.order_by("pk").values_list("temp_id", flat=True)) == [
        "$gear",
        "$bag",
        "$starting1",
        "$starting2",
        "$starting3",
        "$starting4",
        "$starting5",
    ]
    grant = parent.children.get(temp_id="$starting3")
    assert grant.payload["item_ref"] == "$bag"
    assert "coin_bag_item_id" not in grant.payload
    with pytest.raises(ChangeNotApplicable, match="Waiting for: Bundle coin bag"):
        approve_child(grant, admin)

    client.force_login(admin)
    detail = reverse("agent_access:bundle_detail", args=[se_club.slug, parent.pk])
    active.is_active = False
    active.save(update_fields=["is_active"])
    other.is_active = True
    other.save(update_fields=["is_active"])
    response = client.get(detail)
    assert response.status_code == 200
    html = response.content.decode()
    for text in (
        "Waiting for",
        "Bundle gear",
        "Bundle coin bag",
        "$gear",
        "$bag",
        active.name,
        other.name,
        "The active template changed",
    ):
        assert text in html

    approve_url = reverse("agent_access:bundle_approve", args=[se_club.slug, parent.pk])
    assert client.post(approve_url, {"revision": parent.revision}).status_code == 302
    parent.refresh_from_db()
    assert parent.status == ProposedChange.Status.APPROVED
    gear = Item.objects.get(name=GEAR["name"])
    bag = Item.objects.get(name=BAG["name"])
    assert StartingEquipmentClassEntry.objects.get(template=active).lines.get().item == gear
    background = StartingEquipmentBackgroundEntry.objects.get(template=other)
    assert background.lines.get(item=gear).quantity == 2
    rows = StartingEquipmentLevelCoins.objects.filter(template=active)
    assert list(rows.values_list("coin_bag_id", flat=True)) == [bag.pk] * 3
    assert MagicEntitlement.objects.get(template=active, **BAND).count == 1
    html = client.get(detail).content.decode()
    for template in (active, other):
        url = reverse("starting_equipment:template_detail", args=[se_club.slug, template.pk])
        assert f'href="{url}"' in html

    undo_url = reverse("agent_access:bundle_undo", args=[se_club.slug, parent.pk])
    assert client.post(undo_url).status_code == 302
    parent.refresh_from_db()
    assert parent.status == ProposedChange.Status.REVERSED
    assert not Item.objects.filter(pk__in=[gear.pk, bag.pk]).exists()
    assert not StartingEquipmentClassEntry.objects.exists()
    assert not StartingEquipmentBackgroundEntry.objects.exists()
    assert not StartingEquipmentLevelCoins.objects.exists()
    assert not MagicEntitlement.objects.exists()


@pytest.mark.story("A31")
@pytest.mark.parametrize(
    ("setup", "entry", "message"),
    [
        ({}, class_entry(), "Unknown temp id"),
        ({"items": [GEAR]}, {**GRANT, "item_ref": "$gear"}, "not a coin bag"),
        ({"items": [BAG]}, {**GRANT, "item_ref": "$bag", "coin_bag_item_id": 1}, "Both"),
        ({}, class_entry(lines=[{"quantity": 1, "item_ref": ["$gear"]}]), "temporary item ID"),
        (
            {"shops": [{"temp_id": "$shop", "name": "Shop"}]},
            class_entry(lines=[{"quantity": 1, "item_ref": "$shop"}]),
            "is a shop",
        ),
    ],
)
def test_ref_errors(se_club, se_active_template, setup, entry, message):
    with pytest.raises(ChangeInvalid, match=message):
        validate(se_club, {**setup, "starting_entries": [entry]})


@pytest.mark.story("A31")
def test_native_bundle_rejects_forward_ref(se_club, se_active_template):
    entry = class_entry()
    kind = entry.pop("kind")
    with pytest.raises(ChangeInvalid, match="Forward ref"):
        validate(
            se_club,
            {
                "children": [
                    {"temp_id": "$class", "kind": kind, "payload": entry},
                    {"temp_id": "$gear", "kind": "item_create", "payload": {"name": "Gear"}},
                ]
            },
        )


@pytest.mark.story("A31")
def test_overlap_compares_resolved_template_and_moved_class_bounds(
    se_club, se_active_template, se_class_fighter, se_item_sword
):
    template = se_active_template
    entry = StartingEquipmentClassEntry.objects.create(
        template=template,
        class_option=se_class_fighter,
        min_level=2,
        max_level=4,
    )
    lines = [{"item_id": se_item_sword.pk, "quantity": 1}]
    move = class_entry(entry_id=entry.pk, min_level=5, max_level=7, lines=lines)
    remove = {"kind": "starting_class_entry_remove", "entry_id": entry.pk}
    with pytest.raises(ChangeInvalid, match=r"\$starting1 and \$starting2 overlap"):
        validate(se_club, {"starting_entries": [move, remove]})
    with pytest.raises(ChangeInvalid, match=r"\$starting1 and \$starting2 overlap"):
        validate(
            se_club,
            {
                "starting_entries": [
                    GRANT,
                    {**GRANT, "template": template.name.lower(), "min_level": 3, "max_level": 6},
                ]
            },
        )
    assert entry.__class__.objects.get(pk=entry.pk).min_level == 2


@pytest.mark.story("A20")
@pytest.mark.story("A31")
def test_removes_remain_frozen_after_individual_approval(
    mcp, admin, se_active_template, se_class_fighter, se_bg_acolyte
):
    template = se_active_template
    class_row = StartingEquipmentClassEntry.objects.create(
        template=template,
        class_option=se_class_fighter,
        **BAND,
    )
    background = StartingEquipmentBackgroundEntry.objects.create(
        template=template,
        background_option=se_bg_acolyte,
    )
    for level in range(2, 5):
        StartingEquipmentLevelCoins.objects.create(template=template, level=level, coins_cp=25)
    MagicEntitlement.objects.create(template=template, **MAGIC_BAND)
    entries = [
        {"kind": "starting_class_entry_remove", "entry_id": class_row.pk},
        {"kind": "starting_background_entry_remove", "entry_id": background.pk},
        {"kind": "starting_level_remove", **BAND},
        {"kind": "starting_magic_remove", **BAND},
    ]
    args = {"items": [GEAR], "starting_entries": entries, "name": "Removals"}
    parent = propose(mcp, **args)
    for child in parent.children.filter(kind__endswith="_remove"):
        approve_child(child, admin)
    assert not StartingEquipmentClassEntry.objects.exists()
    assert not StartingEquipmentBackgroundEntry.objects.exists()
    assert not StartingEquipmentLevelCoins.objects.exists()
    assert not MagicEntitlement.objects.exists()

    error, result = mcp(
        "update_pending_proposal",
        proposed_change_id=parent.pk,
        payload={**args, "items": [{**GEAR, "value_cp": 20}]},
    )
    assert not error, result
    assert result["structuredContent"]["changed_children"] == ["$gear"]
    for modified, message in (
        (entries[:-1], "cannot be dropped"),
        ([{**entries[0], "entry_id": class_row.pk + 1}, *entries[1:]], "cannot be changed"),
    ):
        error, result = mcp(
            "update_pending_proposal",
            proposed_change_id=parent.pk,
            payload={**args, "starting_entries": modified},
        )
        assert error and message in result["content"][0]["text"]
    approve(parent, admin)
    parent.refresh_from_db()
    undo(parent, admin)
    assert StartingEquipmentClassEntry.objects.filter(template=template).exists()
    assert StartingEquipmentBackgroundEntry.objects.filter(template=template).exists()
    assert StartingEquipmentLevelCoins.objects.filter(template=template).count() == 3
    assert MagicEntitlement.objects.filter(template=template, **MAGIC_BAND).exists()


MAGIC_BAND = {**BAND, "rarity": "common", "count": 1}


@pytest.mark.story("A31")
def test_stale_approval_and_undo_roll_back_other_children(mcp, admin, se_active_template):
    template = se_active_template
    parent = propose(mcp, items=[GEAR], starting_entries=[GRANT, MAGIC])
    row = StartingEquipmentLevelCoins.objects.create(template=template, level=2, coins_cp=1)
    with pytest.raises(ChangeInvalid, match="changed since"):
        approve(parent, admin)
    assert not Item.objects.filter(name=GEAR["name"]).exists()
    assert set(parent.children.values_list("status", flat=True)) == {ProposedChange.Status.PENDING}
    row.delete()

    approve(parent, admin)
    parent.refresh_from_db()
    StartingEquipmentLevelCoins.objects.filter(template=template, level=2).update(coins_cp=1)
    with pytest.raises(ChangeNotUndoable, match="changed after"):
        undo(parent, admin)
    assert MagicEntitlement.objects.filter(template=template, **MAGIC_BAND).exists()
    assert Item.objects.filter(name=GEAR["name"]).exists()
    assert set(parent.children.values_list("status", flat=True)) == {ProposedChange.Status.APPROVED}


@pytest.mark.story("A51")
def test_describe_bundle_argument(describe_via_mcp, se_club, se_connection):
    _, secret = create_token(se_connection.user, se_club, "Starting bundles describe")
    error, data = describe_via_mcp(secret, topic="bundles")
    assert not error, data
    tool = next(tool for tool in data["tools"] if tool["name"] == "propose_bundle")
    field = next(field for field in tool["fields"] if field["name"] == "starting_entries")
    assert not field["required"]
    assert field["type"] == "array"
    assert field["items_type"] == "object"
    assert field["nullable"]
    for text in ("starting_entries", "own template", "lines[*].item_ref", "coin_bag_item_id"):
        assert text in data["bundle_rule"]
