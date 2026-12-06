"""Tests for starting_equipment.magic helpers: entitlement_for_level and magic_claim_done."""

import pytest

from starting_equipment.magic import (
    DMG_MAGIC_TABLE,
    entitlement_for_level,
    magic_claim_done,
)
from starting_equipment.models import MagicEntitlement, MagicStartingSlot

pytestmark = pytest.mark.django_db


# ---------------------------------------------------------------------------
# entitlement_for_level
# ---------------------------------------------------------------------------


def test_entitlement_level_1(magic_template):
    """Level 1 yields no entitlement."""
    assert entitlement_for_level(magic_template, 1) == {}


def test_entitlement_level_2(magic_template):
    """Level 2 gets common x1."""
    assert entitlement_for_level(magic_template, 2) == {"common": 1}


def test_entitlement_level_4(magic_template):
    """Level 4 gets common x1."""
    assert entitlement_for_level(magic_template, 4) == {"common": 1}


def test_entitlement_level_5(magic_template):
    """Level 5 gets common x1 + uncommon x1."""
    assert entitlement_for_level(magic_template, 5) == {
        "common": 1,
        "uncommon": 1,
    }


def test_entitlement_level_10(magic_template):
    """Level 10 gets common x1 + uncommon x1."""
    assert entitlement_for_level(magic_template, 10) == {
        "common": 1,
        "uncommon": 1,
    }


def test_entitlement_level_11(magic_template):
    """Level 11 gets common x2 + uncommon x3 + rare x1."""
    assert entitlement_for_level(magic_template, 11) == {
        "common": 2,
        "uncommon": 3,
        "rare": 1,
    }


def test_entitlement_level_16(magic_template):
    """Level 16 gets common x2 + uncommon x3 + rare x1."""
    assert entitlement_for_level(magic_template, 16) == {
        "common": 2,
        "uncommon": 3,
        "rare": 1,
    }


def test_entitlement_level_17(magic_template):
    """Level 17 gets common x2 + uncommon x4 + rare x3 + very_rare x1."""
    assert entitlement_for_level(magic_template, 17) == {
        "common": 2,
        "uncommon": 4,
        "rare": 3,
        "very_rare": 1,
    }


def test_entitlement_level_20(magic_template):
    """Level 20 gets common x2 + uncommon x4 + rare x3 + very_rare x1."""
    assert entitlement_for_level(magic_template, 20) == {
        "common": 2,
        "uncommon": 4,
        "rare": 3,
        "very_rare": 1,
    }


def test_entitlement_level_21(magic_template):
    """Level 21: above the top band, so no rows match."""
    assert entitlement_for_level(magic_template, 21) == {}


def test_entitlement_none_template():
    """None template gives empty dict."""
    assert entitlement_for_level(None, 5) == {}


def test_entitlement_template_no_rows(club, template):
    """Template with no entitlement rows gives empty dict."""
    assert entitlement_for_level(template, 5) == {}


def test_entitlement_custom_edited_row(club, magic_template):
    """Editing an existing row changes the result."""
    MagicEntitlement.objects.filter(
        template=magic_template, min_level=2, max_level=4, rarity="common"
    ).update(count=3)
    assert entitlement_for_level(magic_template, 3) == {"common": 3}


def test_entitlement_keys_in_rarity_order(magic_template):
    """Returned keys are in rarity order (common first), no zero keys."""
    result = entitlement_for_level(magic_template, 17)
    keys = list(result.keys())
    assert keys == ["common", "uncommon", "rare", "very_rare"]


def test_entitlement_table_matches_dmg_magic_table(club):
    """The seeded data matches DMG_MAGIC_TABLE exactly."""
    from starting_equipment.models import StartingEquipmentTemplate

    for template in StartingEquipmentTemplate.objects.all():
        rows = MagicEntitlement.objects.filter(template=template)
        table_set = {(r.min_level, r.max_level, r.rarity, r.count) for r in rows}
        dmg_set = set(DMG_MAGIC_TABLE)
        assert table_set == dmg_set, f"Template {template.name}: {table_set} != {dmg_set}"


# ---------------------------------------------------------------------------
# magic_claim_done
# ---------------------------------------------------------------------------


def test_magic_claim_done_no_active_template(club, character_with_class_bg):
    """No active template means nothing to entitle, so claim is done."""
    assert magic_claim_done(character_with_class_bg) is True


def test_magic_claim_done_level_1(club, character_with_class_bg):
    """Level 1 with no slots: entitlement is {}, so claim is done."""
    character_with_class_bg.level = 1
    assert magic_claim_done(character_with_class_bg) is True


def test_magic_claim_done_no_slots_but_entitlement_exists(club, character_with_class_bg):
    """No slots but entitlement exists at this level -> not done."""
    character_with_class_bg.level = 5
    from starting_equipment.models import StartingEquipmentTemplate

    template = StartingEquipmentTemplate.objects.create(
        club=club, name="Active Template", is_active=True
    )
    MagicEntitlement.objects.create(
        template=template, min_level=5, max_level=10, rarity="common", count=1
    )
    assert magic_claim_done(character_with_class_bg) is False


def test_magic_claim_done_all_slots_picked_or_requested(
    club, character_with_class_bg, make_magic_item
):
    """All slots picked or requested -> done."""
    from starting_equipment.models import StartingEquipmentTemplate

    StartingEquipmentTemplate.objects.create(club=club, name="Active Template", is_active=True)
    item = make_magic_item(name="Picked Item")
    MagicStartingSlot.objects.create(
        character=character_with_class_bg,
        rarity="common",
        position=1,
        state="picked",
        item=item,
    )
    MagicStartingSlot.objects.create(
        character=character_with_class_bg,
        rarity="common",
        position=2,
        state="requested",
    )
    assert magic_claim_done(character_with_class_bg) is True


def test_magic_claim_done_one_slot_open(club, character_with_class_bg):
    """One slot open -> not done."""
    from starting_equipment.models import StartingEquipmentTemplate

    StartingEquipmentTemplate.objects.create(club=club, name="Active Template", is_active=True)
    MagicStartingSlot.objects.create(
        character=character_with_class_bg,
        rarity="common",
        position=1,
        state="open",
    )
    assert magic_claim_done(character_with_class_bg) is False


def test_magic_claim_done_slots_exist_table_emptied(club, character_with_class_bg, make_magic_item):
    """Slots exist and table later emptied -> still decided by slots."""
    from starting_equipment.models import StartingEquipmentTemplate

    StartingEquipmentTemplate.objects.create(club=club, name="Active Template", is_active=True)
    item = make_magic_item(name="Picked Item")
    MagicStartingSlot.objects.create(
        character=character_with_class_bg,
        rarity="common",
        position=1,
        state="picked",
        item=item,
    )
    assert magic_claim_done(character_with_class_bg) is True


# ---------------------------------------------------------------------------
# Stubs raise NotImplementedError
# ---------------------------------------------------------------------------


def test_stubs_raise_not_implemented():
    """All four stubs raise NotImplementedError."""
    from starting_equipment.magic import (
        decide_request,
        ensure_slots,
        pick_item_for_slot,
        request_item_for_slot,
    )

    with pytest.raises(NotImplementedError):
        ensure_slots(None, None)
    with pytest.raises(NotImplementedError):
        pick_item_for_slot(None, None, None)
    with pytest.raises(NotImplementedError):
        request_item_for_slot(None, "name", "desc", None)
    with pytest.raises(NotImplementedError):
        decide_request(None, None, True)


# ---------------------------------------------------------------------------
# DMG_MAGIC_TABLE contents
# ---------------------------------------------------------------------------


def test_dmg_magic_table_contents():
    """DMG_MAGIC_TABLE has the expected entries."""
    expected = {
        (2, 4, "common", 1),
        (5, 10, "common", 1),
        (5, 10, "uncommon", 1),
        (11, 16, "common", 2),
        (11, 16, "uncommon", 3),
        (11, 16, "rare", 1),
        (17, 20, "common", 2),
        (17, 20, "uncommon", 4),
        (17, 20, "rare", 3),
        (17, 20, "very_rare", 1),
    }
    assert set(DMG_MAGIC_TABLE) == expected
