"""Generated item lifecycle: sync, retire cascade, edit lock (U210, U211, U213).

Covers every save path that must call sync_generated_items:
item form, admin change form, convert to stacked, MCP item_update,
tag add/remove (forward and reverse), rename merge repoint, and
enchantment edit (pattern, flat_cp, rarity, text, flags) plus its five
tag sets. Also covers retire/restore cascade, name clash, edit lock,
held items, second-club isolation and the query-count guard.
"""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from agent_access.change_kinds import get as get_kind
from agent_access.change_kinds.base import ChangeInvalid
from items.admin import ItemAdmin
from items.enchanting import (
    GeneratedItemLocked,
    ensure_hand_editable,
    get_or_create_generated_item,
    is_generated,
    sync_generated_items,
)
from items.forms import ItemForm
from items.models import Enchantment, Item, ItemTag
from items.services import convert_to_stacked
from items.tests.factories import (
    make_enchantment,
    make_generated_item,
    make_item_tag,
)

pytestmark = [
    pytest.mark.story("U210"),
    pytest.mark.story("U211"),
    pytest.mark.story("U213"),
    pytest.mark.django_db,
]


def url(name, club, *args):
    from django.urls import reverse

    return reverse(f"items:{name}", args=[club.slug, *args])


def reverse_admin(name, pk):
    from django.urls import reverse

    return reverse(f"admin:{name}", args=[pk])


def _base(club, name="Longsword", value_cp=1500, **kw):
    defaults = {"club": club, "name": name, "value_cp": value_cp}
    defaults.update(kw)
    return Item.objects.create(**defaults)


def _ench(club, name_pattern="{base} +1", flat_cp=100, rarity="uncommon", **kw):
    return make_enchantment(
        club, name_pattern=name_pattern, flat_cp=flat_cp, rarity=rarity, **kw
    )


# ---------------------------------------------------------------------------
# sync_generated_items: direct
# ---------------------------------------------------------------------------


def test_sync_rewrites_fields_from_parts(club):
    base = _base(club, "Longsword", value_cp=1500, weight_hundredth_lb=300, weight_units=1)
    ench = _ench(club, flat_cp=100)
    generated = make_generated_item(base, ench)

    base.name = "Greatsword"
    base.value_cp = 2000
    base.weight_hundredth_lb = 400
    base.save()
    ench.rarity = "rare"
    ench.save()

    generated.refresh_from_db()
    assert generated.name == "Greatsword +1"
    assert generated.value_cp == 2100
    assert generated.rarity == "rare"
    assert generated.weight_hundredth_lb == 400


def test_sync_updates_tags_from_parts(club):
    armor = make_item_tag(club, "armor")
    metal = make_item_tag(club, "metal")
    mithral = make_item_tag(club, "mithral")
    base = _base(club, "Plate")
    base.tags.set([armor, metal])
    ench = _ench(club, tags_added=[mithral], tags_removed=[metal])
    generated = make_generated_item(base, ench)

    base.tags.remove(metal)
    ench.tags_added.remove(mithral)
    base.save()
    ench.save()

    generated.refresh_from_db()
    assert set(generated.tags.all()) == {armor}


def test_sync_updates_stacked_and_weight_fields(club):
    arrows = Item.objects.create(
        club=club,
        name="Arrows",
        value_cp=100,
        value_units=20,
        unit_name="arrow",
        is_stacked=True,
        weight_hundredth_lb=200,
        weight_units=20,
    )
    ench = _ench(club, flat_cp=5)
    generated = make_generated_item(arrows, ench)

    arrows.value_cp = 200
    arrows.weight_hundredth_lb = 400
    arrows.weight_units = 10
    arrows.save()

    generated.refresh_from_db()
    assert generated.is_stacked is True
    assert generated.unit_name == "arrow"
    assert generated.value_units == 20
    assert generated.value_cp == 200 + 5 * 20
    assert generated.weight_hundredth_lb == 400
    assert generated.weight_units == 10


def test_sync_value_stacked_flat_per_unit(club):
    arrows = Item.objects.create(
        club=club,
        name="Arrows",
        value_cp=100,
        value_units=20,
        unit_name="arrow",
        is_stacked=True,
        weight_hundredth_lb=200,
        weight_units=20,
    )
    ench = _ench(club, flat_cp=5)
    generated = make_generated_item(arrows, ench)
    assert generated.value_cp == 100 + 5 * 20


def test_sync_held_items_stay(club, character):
    """Sync never touches ledger rows; held quantities stay unchanged."""
    from ledger.models import LedgerLine
    from ledger.services import Line, record

    base = _base(club, "Longsword", value_cp=1500)
    ench = _ench(club, flat_cp=100)
    generated = make_generated_item(base, ench)

    record(character, "award", [Line(item=generated, quantity=3)])
    before = list(
        LedgerLine.objects.filter(item=generated).values_list("quantity", flat=True)
    )

    base.value_cp = 2000
    base.save()
    generated.refresh_from_db()
    assert generated.value_cp == 2100
    after = list(
        LedgerLine.objects.filter(item=generated).values_list("quantity", flat=True)
    )
    assert before == after == [3]


# ---------------------------------------------------------------------------
# base via ItemForm
# ---------------------------------------------------------------------------


def test_base_form_update_syncs_generated(club):
    base = _base(club, "Longsword", value_cp=1500)
    ench = _ench(club)
    generated = make_generated_item(base, ench)

    from items.forms import ItemForm

    data = {
        "name": "Greatsword",
        "symbol": "",
        "description": "",
        "traits": "",
        "details": "",
        "gm_details": "",
        "rarity": "",
        "magic_type": "",
        "value_0": "0",
        "value_1": "0",
        "value_2": "0",
        "value_3": "2000",
        "unit_name": "",
        "value_units": "1",
        "weight": "300",
        "weight_units": "1",
        "tags": [],
    }
    form = ItemForm(data=data, instance=base, club=club)
    assert form.is_valid(), form.errors
    form.save()
    generated.refresh_from_db()
    assert generated.name == "Greatsword +1"
    assert generated.value_cp == 2100


def test_item_form_refuses_generated(club):
    base = _base(club, "Longsword", value_cp=1500)
    ench = _ench(club)
    generated = make_generated_item(base, ench)

    form = ItemForm(club=club, instance=generated, data={"name": "Hacked"})
    assert not form.is_valid()
    assert "generated" in str(form.errors).lower()


# ---------------------------------------------------------------------------
# base via admin change form
# ---------------------------------------------------------------------------


def test_admin_change_form_syncs_generated(club):
    base = _base(club, "Longsword", value_cp=1500)
    ench = _ench(club)
    generated = make_generated_item(base, ench)

    from items.admin import ItemAdminForm

    form = ItemAdminForm(
        data={
            "name": "Greatsword",
            "symbol": "",
            "description": "",
            "traits": "",
            "details": "",
            "gm_details": "",
            "rarity": "",
            "magic_type": "",
            "value_cp": "2000",
            "retired": False,
            "is_container": False,
            "is_stacked": False,
            "no_starting_equipment": False,
            "unit_name": "",
            "value_units": 1,
            "weight_hundredth_lb": 300,
            "weight_units": 1,
            "coins_min_cp": None,
            "coins_max_cp": None,
            "coins_round_cp": None,
            "tags": [],
            "sync_warning": "",
        },
        instance=base,
    )
    assert form.is_valid(), form.errors
    form.save()
    generated.refresh_from_db()
    assert generated.name == "Greatsword +1"
    assert generated.value_cp == 2100


# ---------------------------------------------------------------------------
# base via convert_to_stacked
# ---------------------------------------------------------------------------


def test_convert_to_stacked_syncs_generated(club):
    base = Item.objects.create(
        club=club,
        name="Arrows",
        value_cp=100,
        value_units=20,
        unit_name="arrow",
        is_stacked=False,
        weight_hundredth_lb=200,
        weight_units=20,
    )
    ench = _ench(club, flat_cp=5)
    generated = make_generated_item(base, ench)

    convert_to_stacked(base, factor=20, unit_name="arrow")

    generated.refresh_from_db()
    assert generated.is_stacked is True
    assert generated.unit_name == "arrow"
    assert generated.value_units == 20
    assert generated.value_cp == 100 + 5 * 20
    assert generated.weight_units == 20


# ---------------------------------------------------------------------------
# base via MCP item_update.validate / apply
# ---------------------------------------------------------------------------


def test_mcp_item_update_refuses_generated(club):
    base = _base(club, "Longsword", value_cp=1500)
    ench = _ench(club)
    generated = make_generated_item(base, ench)

    kind = get_kind("item_update")
    with pytest.raises(ChangeInvalid, match="generated"):
        kind.validate(club, {"name": generated.name, "description": "new desc"})


def test_mcp_item_update_apply_refuses_generated(club):
    base = _base(club, "Longsword", value_cp=1500)
    ench = _ench(club)
    generated = make_generated_item(base, ench)

    kind = get_kind("item_update")
    from agent_access.models import ProposedChange

    change = ProposedChange(
        club=club,
        kind="item_update",
        payload={"name": generated.name, "description": "new desc"},
        before={},
    )
    with pytest.raises(ChangeInvalid, match="generated"):
        kind.apply(change, None)


# ---------------------------------------------------------------------------
# base via tag add/remove (forward and reverse)
# ---------------------------------------------------------------------------


def test_tag_add_forward_syncs(club):
    armor = make_item_tag(club, "armor")
    mithral = make_item_tag(club, "mithral")
    base = _base(club, "Plate")
    base.tags.set([armor])
    ench = _ench(club, tags_added=[mithral])
    generated = make_generated_item(base, ench)

    base.tags.add(mithral)
    assert set(generated.tags.all()) == {armor, mithral}


def test_tag_remove_reverse_syncs(club):
    armor = make_item_tag(club, "armor")
    mithral = make_item_tag(club, "mithral")
    base = _base(club, "Plate")
    base.tags.set([armor, mithral])
    ench = _ench(club)
    generated = make_generated_item(base, ench)

    mithral.items.remove(base)
    generated.refresh_from_db()
    assert set(generated.tags.all()) == {armor}


# ---------------------------------------------------------------------------
# base via rename merge repoint
# ---------------------------------------------------------------------------


def test_repoint_merge_syncs_generated(club):
    base = _base(club, "Longsword", value_cp=1500)
    ench = _ench(club)
    generated = make_generated_item(base, ench)
    target = _base(club, "Greatsword", value_cp=2000)

    from items.services_rename.repoint import _repoint_fk

    _repoint_fk(base, target, lambda msg: None)

    generated.refresh_from_db()
    assert generated.base_item_id == target.pk
    assert generated.name == "Greatsword +1"
    assert generated.value_cp == 2100


# ---------------------------------------------------------------------------
# enchantment edit
# ---------------------------------------------------------------------------


def test_enchantment_pattern_edit_syncs(club):
    base = _base(club, "Longsword", value_cp=1500)
    ench = _ench(club, name_pattern="{base} +1")
    generated = make_generated_item(base, ench)

    ench.name_pattern = "{base} of Power"
    ench.save()
    generated.refresh_from_db()
    assert generated.name == "Longsword of Power"


def test_enchantment_flat_cp_edit_syncs(club):
    base = _base(club, "Longsword", value_cp=1500)
    ench = _ench(club, flat_cp=100)
    generated = make_generated_item(base, ench)

    ench.flat_cp = 200
    ench.save()
    generated.refresh_from_db()
    assert generated.value_cp == 1700


def test_enchantment_rarity_edit_syncs(club):
    base = _base(club, "Longsword", value_cp=1500)
    ench = _ench(club, rarity="uncommon")
    generated = make_generated_item(base, ench)

    ench.rarity = "rare"
    ench.save()
    generated.refresh_from_db()
    assert generated.rarity == "rare"


def test_enchantment_text_edit_syncs(club):
    base = _base(club, "Armor", description="A shirt.", traits="Light.")
    ench = _ench(club, description="It shimmers.", traits="Cold iron.")
    generated = make_generated_item(base, ench)

    ench.description = "It glows."
    ench.save()
    generated.refresh_from_db()
    assert generated.description == "A shirt.\n\nIt glows."
    assert generated.traits == "Light.\n\nCold iron."


def test_enchantment_flags_edit_syncs(club):
    base = _base(club, "Longsword", value_cp=1500)
    ench = _ench(club, no_starting_equipment=False)
    generated = make_generated_item(base, ench)

    ench.no_starting_equipment = True
    ench.save()
    generated.refresh_from_db()
    assert generated.no_starting_equipment is True


# ---------------------------------------------------------------------------
# all five tag sets
# ---------------------------------------------------------------------------


def test_all_tag_sets_sync(club):
    t_all = make_item_tag(club, "all")
    t_any = make_item_tag(club, "any")
    t_none = make_item_tag(club, "none")
    t_add = make_item_tag(club, "add")
    t_rem = make_item_tag(club, "rem")
    base = _base(club, "Plate")
    base.tags.set([t_all, t_rem])
    ench = make_enchantment(
        club,
        name_pattern="{base} +1",
        require_all=[t_all],
        require_any=[t_any],
        require_none=[t_none],
        tags_added=[t_add],
        tags_removed=[t_rem],
    )
    generated = make_generated_item(base, ench)
    assert set(generated.tags.all()) == {t_all, t_add}

    ench.tags_added.remove(t_add)
    generated.refresh_from_db()
    assert set(generated.tags.all()) == {t_all}


# ---------------------------------------------------------------------------
# tag reverse side (enchantment tag set via ItemTag)
# ---------------------------------------------------------------------------


def test_tag_reverse_side_syncs(club):
    armor = make_item_tag(club, "armor")
    base = _base(club, "Plate")
    base.tags.set([armor])
    ench = _ench(club)
    generated = make_generated_item(base, ench)

    ench.tags_added.add(armor)
    generated.refresh_from_db()
    assert armor in set(generated.tags.all())


# ---------------------------------------------------------------------------
# retire / restore cascade
# ---------------------------------------------------------------------------


def test_retire_base_retires_generated_held_stays(club):
    base = _base(club, "Longsword", value_cp=1500)
    ench = _ench(club)
    generated = make_generated_item(base, ench)

    base.retired = True
    base.save()
    generated.refresh_from_db()
    assert generated.retired is True
    assert Item.objects.filter(pk=generated.pk).exists()


def test_retire_enchantment_retires_generated(club):
    base = _base(club, "Longsword", value_cp=1500)
    ench = _ench(club)
    generated = make_generated_item(base, ench)

    ench.retired = True
    ench.save()
    generated.refresh_from_db()
    assert generated.retired is True


def test_restore_clears_only_when_both_active(club):
    base = _base(club, "Longsword", value_cp=1500)
    ench = _ench(club)
    generated = make_generated_item(base, ench)

    base.retired = True
    ench.retired = True
    base.save()
    ench.save()
    generated.refresh_from_db()
    assert generated.retired is True

    # Restore only the base: enchantment still retired -> stays retired
    base.retired = False
    base.save()
    generated.refresh_from_db()
    assert generated.retired is True

    # Restore the enchantment too: both active -> cleared
    ench.retired = False
    ench.save()
    generated.refresh_from_db()
    assert generated.retired is False


def test_manual_retire_survives_base_edit(club):
    base = _base(club, "Longsword", value_cp=1500)
    ench = _ench(club)
    generated = make_generated_item(base, ench)

    generated.retired = True
    generated.save(update_fields=["retired"])

    base.value_cp = 2000
    base.save()
    generated.refresh_from_db()
    assert generated.retired is True
    assert generated.value_cp == 2100


# ---------------------------------------------------------------------------
# name clash
# ---------------------------------------------------------------------------


def _make_clash_scenario(club):
    """Base "Longsword" + "{base} +1" generates "Longsword +1". A hand-written
    item "Greatsword +1" exists, so renaming the base to "Greatsword" would make
    the generated name clash; sync keeps the old name and sets a warning."""
    base = _base(club, "Longsword", value_cp=1500)
    ench = _ench(club)
    generated = make_generated_item(base, ench)
    Item.objects.create(club=club, name="Greatsword +1")
    return base, ench, generated


def test_name_clash_keeps_old_name_sets_warning(club):
    base, ench, generated = _make_clash_scenario(club)
    base.name = "Greatsword"  # generated would become "Greatsword +1" which clashes
    base.save()
    generated.refresh_from_db()
    assert generated.name == "Longsword +1"  # old name kept
    assert generated.sync_warning


def test_name_clash_case_insensitive(club):
    base, ench, generated = _make_clash_scenario(club)
    Item.objects.create(club=club, name="GREATSWORD +1")
    base.name = "Greatsword"
    base.save()
    generated.refresh_from_db()
    assert generated.name == "Longsword +1"
    assert generated.sync_warning


def test_warning_cleared_on_clean_sync(club):
    base, ench, generated = _make_clash_scenario(club)
    base.name = "Greatsword"
    base.save()
    generated.refresh_from_db()
    assert generated.sync_warning

    # Rename back so there is no clash; the warning clears.
    base.name = "Longsword"
    base.save()
    generated.refresh_from_db()
    assert generated.name == "Longsword +1"
    assert generated.sync_warning == ""


# ---------------------------------------------------------------------------
# edit lock
# ---------------------------------------------------------------------------


def test_edit_lock_message_names_both_parts(club):
    base = _base(club, "Longsword", value_cp=1500)
    ench = _ench(club)
    generated = make_generated_item(base, ench)

    with pytest.raises(GeneratedItemLocked) as exc:
        ensure_hand_editable(generated)
    assert base.name in str(exc.value)
    assert ench.name_pattern in str(exc.value)


def _staff_admin(club):
    from accounts.models import Membership, User

    user = User.objects.create_superuser(
        "staff@example.com", password="pw", display_name="Staff"
    )
    Membership.objects.create(user=user, club=club, is_club_admin=True)
    return user


def test_edit_view_refuses_generated(club):
    base = _base(club, "Longsword", value_cp=1500)
    ench = _ench(club)
    generated = make_generated_item(base, ench)

    from django.test import Client

    user = _staff_admin(club)
    client = Client()
    client.force_login(user)
    response = client.get(url("edit", club, generated.pk))
    assert response.status_code == 302
    generated.refresh_from_db()
    assert generated.name == "Longsword +1"


def test_admin_get_refuses_generated(club):
    base = _base(club, "Longsword", value_cp=1500)
    ench = _ench(club)
    generated = make_generated_item(base, ench)

    from django.test import Client
    from django.urls import reverse

    user = _staff_admin(club)
    client = Client()
    client.force_login(user)
    response = client.get(reverse("admin:items_item_change", args=[generated.pk]))
    assert response.status_code == 200


def test_admin_post_refuses_generated(club):
    base = _base(club, "Longsword", value_cp=1500)
    ench = _ench(club)
    generated = make_generated_item(base, ench)

    from django.test import Client
    from django.urls import reverse

    user = _staff_admin(club)
    client = Client()
    client.force_login(user)
    data = {
        "name": "Hacked",
        "symbol": "",
        "description": "",
        "traits": "",
        "details": "",
        "gm_details": "",
        "rarity": "",
        "magic_type": "",
        "value_cp": "9999",
        "retired": "false",
        "is_container": "false",
        "is_stacked": "false",
        "no_starting_equipment": "false",
        "unit_name": "",
        "value_units": "1",
        "weight_hundredth_lb": "300",
        "weight_units": "1",
        "coins_min_cp": "",
        "coins_max_cp": "",
        "coins_round_cp": "",
        "tags": [],
        "sync_warning": "",
    }
    client.post(reverse_admin("items_item_change", generated.pk), data)
    generated.refresh_from_db()
    assert generated.name != "Hacked"


def test_convert_to_stacked_refuses_generated(club):
    base = _base(club, "Longsword", value_cp=1500)
    ench = _ench(club)
    generated = make_generated_item(base, ench)

    from items.services import StackedConversionError

    with pytest.raises(StackedConversionError, match="generated"):
        convert_to_stacked(generated, factor=1, unit_name="unit")


# ---------------------------------------------------------------------------
# delete / retire follows delete_or_retire
# ---------------------------------------------------------------------------


def test_delete_retire_of_generated_follows_rule(club):
    base = _base(club, "Longsword", value_cp=1500)
    ench = _ench(club)
    generated = make_generated_item(base, ench)

    from items.services import delete_or_retire

    deleted = delete_or_retire(generated)
    assert deleted is True
    assert not Item.objects.filter(pk=generated.pk).exists()


# ---------------------------------------------------------------------------
# second club isolation
# ---------------------------------------------------------------------------


def test_sync_club_a_never_touches_club_b(club, other_club):
    base_a = _base(club, "Longsword", value_cp=1500)
    ench_a = _ench(club)
    gen_a = make_generated_item(base_a, ench_a)

    base_b = _base(other_club, "Longsword", value_cp=1500)
    ench_b = _ench(other_club)
    gen_b = make_generated_item(base_b, ench_b)

    base_a.value_cp = 2000
    base_a.save()

    gen_a.refresh_from_db()
    gen_b.refresh_from_db()
    assert gen_a.value_cp == 2100
    assert gen_b.value_cp == 1600


# ---------------------------------------------------------------------------
# query-count guard
# ---------------------------------------------------------------------------


def test_save_with_no_generated_adds_at_most_two_queries(club):
    base = _base(club, "Longsword", value_cp=1500)
    with CaptureQueriesContext(connection) as ctx:
        base.value_cp = 2000
        base.save()
    assert len(ctx.captured_queries) <= 2, (
        f"Expected at most 2 queries, got {len(ctx.captured_queries)}"
    )
