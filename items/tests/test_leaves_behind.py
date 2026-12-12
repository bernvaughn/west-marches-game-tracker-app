"""Tests for Item.leaves_behind / leaves_behind_qty (story: leave an empty behind)."""

import pytest
from django.core.exceptions import ValidationError

from items.forms import ItemForm
from items.leaves_behind import (
    MAX_LEAVES_BEHIND_QTY,
    leftover_for,
    validate_leaves_behind_qty,
    validate_leaves_behind_target,
)
from items.models import Item
from items.where_used import item_usage, usage_warnings

pytestmark = [pytest.mark.django_db]


def make_item(club, name, **kw):
    return Item.objects.create(club=club, name=name, value_cp=10, **kw)


# ---------------------------------------------------------------------------
# Model validation
# ---------------------------------------------------------------------------


def test_clean_allows_empty_target(club, item):
    item.leaves_behind = None
    item.leaves_behind_qty = 1
    item.clean()  # no error


def test_clean_refuses_self_reference(club, item):
    item.leaves_behind = item
    with pytest.raises(ValidationError) as exc:
        item.clean()
    assert "leaves_behind" in exc.value.message_dict


def test_clean_refuses_other_club(club, other_club, item):
    foreign = make_item(other_club, "Foreign vial")
    item.leaves_behind = foreign
    with pytest.raises(ValidationError) as exc:
        item.clean()
    assert "leaves_behind" in exc.value.message_dict


def test_clean_refuses_retired_target(club, item):
    vial = make_item(club, "Empty vial", retired=True)
    item.leaves_behind = vial
    with pytest.raises(ValidationError) as exc:
        item.clean()
    assert "leaves_behind" in exc.value.message_dict


def test_clean_allows_unchanged_retired_target(club, item):
    vial = make_item(club, "Empty vial", retired=True)
    item.leaves_behind = vial
    item.save()
    # Re-saving with the same (retired) target is allowed: no change.
    item.clean()


def test_clean_refuses_loop(club):
    a = make_item(club, "Potion A")
    b = make_item(club, "Vial B")
    a.leaves_behind = b
    a.save()
    b.leaves_behind = a  # would close a loop A -> B -> A
    with pytest.raises(ValidationError) as exc:
        b.clean()
    assert "leaves_behind" in exc.value.message_dict


def test_clean_allows_one_hop_chain(club):
    """A -> B -> C is allowed: one consume runs only one hop."""
    a = make_item(club, "Potion A")
    b = make_item(club, "Vial B")
    c = make_item(club, "Cork C")
    b.leaves_behind = c
    b.save()
    a.leaves_behind = b
    a.clean()  # no error


@pytest.mark.parametrize("qty", [0, 100, -1, MAX_LEAVES_BEHIND_QTY + 1])
def test_qty_bounds_refused(club, item, qty):
    item.leaves_behind_qty = qty
    with pytest.raises(ValidationError):
        item.clean()


@pytest.mark.parametrize("qty", [1, 99, MAX_LEAVES_BEHIND_QTY])
def test_qty_bounds_allowed(club, item, qty):
    item.leaves_behind_qty = qty
    item.clean()


def test_validate_qty_rejects_bool_and_junk():
    with pytest.raises(ValidationError):
        validate_leaves_behind_qty(True)
    with pytest.raises(ValidationError):
        validate_leaves_behind_qty("abc")
    assert validate_leaves_behind_qty("7") == 7


def test_validate_target_none_ok(club, item):
    validate_leaves_behind_target(item, None)


# ---------------------------------------------------------------------------
# leftover_for
# ---------------------------------------------------------------------------


def test_leftover_for_returns_target(club):
    potion = make_item(club, "Potion")
    vial = make_item(club, "Empty vial")
    potion.leaves_behind = vial
    potion.save()
    assert leftover_for(potion) == vial


def test_leftover_for_none_when_unset_or_retired(club):
    potion = make_item(club, "Potion")
    assert leftover_for(potion) is None
    vial = make_item(club, "Empty vial", retired=True)
    potion.leaves_behind = vial
    potion.save()
    assert leftover_for(potion) is None


# ---------------------------------------------------------------------------
# ItemForm
# ---------------------------------------------------------------------------


def _form_data(**overrides):
    data = {
        "name": "Healing potion",
        "symbol": "🧪",
        "description": "",
        "traits": "",
        "details": "",
        "gm_details": "",
        "rarity": "common",
        "magic_type": "potion",
        "tags": [],
        "value": "50 gp",
        "is_stacked": "",
        "unit_name": "",
        "value_units": "1",
        "weight": "",
        "weight_units": "1",
        "no_starting_equipment": "",
        "leaves_behind": "",
        "leaves_behind_qty": "1",
    }
    data.update(overrides)
    return data


def test_item_form_sets_and_clears_leaves_behind(club):
    vial = make_item(club, "Empty vial")
    form = ItemForm(data=_form_data(leaves_behind=str(vial.pk), leaves_behind_qty="2"), club=club)
    assert form.is_valid(), form.errors
    potion = form.save()
    assert potion.leaves_behind_id == vial.pk
    assert potion.leaves_behind_qty == 2

    # Clearing the target resets the quantity to the default.
    form = ItemForm(
        data=_form_data(name="Healing potion", leaves_behind="", leaves_behind_qty="5"),
        club=club,
        instance=potion,
    )
    assert form.is_valid(), form.errors
    potion = form.save()
    assert potion.leaves_behind_id is None
    assert potion.leaves_behind_qty == 1


def test_item_form_refuses_self_and_loop(club):
    potion = make_item(club, "Healing potion")
    vial = make_item(club, "Empty vial")
    potion.leaves_behind = vial
    potion.save()
    # Keeping the existing link (potion -> vial) is allowed.
    form = ItemForm(
        data=_form_data(name="Healing potion", leaves_behind=str(vial.pk)),
        club=club,
        instance=potion,
    )
    assert form.is_valid(), form.errors
    # Pointing vial back at potion would close a loop (potion -> vial -> potion).
    form = ItemForm(
        data=_form_data(name="Empty vial", leaves_behind=str(potion.pk)),
        club=club,
        instance=vial,
    )
    assert not form.is_valid()
    assert "leaves_behind" in form.errors
    # Self-reference is refused too.
    form = ItemForm(
        data=_form_data(name="Healing potion", leaves_behind=str(potion.pk)),
        club=club,
        instance=potion,
    )
    assert not form.is_valid()
    assert "leaves_behind" in form.errors


def test_item_form_refuses_retired_and_foreign(club, other_club):
    retired = make_item(club, "Old vial", retired=True)
    foreign = make_item(other_club, "Foreign vial")
    form = ItemForm(data=_form_data(leaves_behind=str(retired.pk)), club=club)
    assert not form.is_valid() or form.is_valid() is False
    # Retired target is not in the queryset, so it is an invalid choice.
    assert "leaves_behind" in form.errors
    form = ItemForm(data=_form_data(leaves_behind=str(foreign.pk)), club=club)
    assert not form.is_valid()
    assert "leaves_behind" in form.errors


def test_item_form_queryset_excludes_self_and_retired(club):
    potion = make_item(club, "Potion")
    vial = make_item(club, "Vial")
    retired = make_item(club, "Old vial", retired=True)
    form = ItemForm(club=club, instance=potion)
    pks = set(form.fields["leaves_behind"].queryset.values_list("pk", flat=True))
    assert vial.pk in pks
    assert potion.pk not in pks
    assert retired.pk not in pks


# ---------------------------------------------------------------------------
# Enchanted (generated) items inherit
# ---------------------------------------------------------------------------


def test_generated_item_inherits_leaves_behind(club):
    from items.tests.factories import make_enchantment, make_generated_item

    potion = make_item(club, "Healing potion")
    vial = make_item(club, "Empty vial")
    potion.leaves_behind = vial
    potion.leaves_behind_qty = 3
    potion.save()
    enchantment = make_enchantment(club)
    generated = make_generated_item(potion, enchantment)
    assert generated.leaves_behind_id == vial.pk
    assert generated.leaves_behind_qty == 3


# ---------------------------------------------------------------------------
# Where-used report and warnings
# ---------------------------------------------------------------------------


def test_where_used_lists_leavers(club):
    potion = make_item(club, "Potion")
    vial = make_item(club, "Empty vial")
    potion.leaves_behind = vial
    potion.leaves_behind_qty = 2
    potion.save()
    usage = item_usage(club, vial, can_see_gm=True)
    assert usage["leaves_behind_from_total"] == 1
    row = usage["leaves_behind_from"][0]
    assert row["item_name"] == "Potion"
    assert row["qty"] == 2
    assert usage["total_references"] >= 1


def test_usage_warnings_mention_leavers(club):
    potion = make_item(club, "Potion")
    vial = make_item(club, "Empty vial")
    potion.leaves_behind = vial
    potion.save()
    warnings = usage_warnings(club, "item_retire", {"name": "Empty vial"}, can_see_gm=True)
    assert any("leaving it behind" in w for w in warnings)


# ---------------------------------------------------------------------------
# Demo seed
# ---------------------------------------------------------------------------


def test_demo_seed_potion_leaves_vial(club):
    from items.demo import seed

    seed(club)
    potion = Item.objects.get(club=club, name="Healing potion")
    vial = Item.objects.get(club=club, name="Empty vial")
    assert potion.leaves_behind_id == vial.pk
    assert potion.leaves_behind_qty == 1
    # Idempotent: a re-run keeps an admin-set link.
    potion.leaves_behind = None
    potion.save(update_fields=["leaves_behind"])
    seed(club)
    potion.refresh_from_db()
    assert potion.leaves_behind_id == vial.pk
