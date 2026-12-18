"""Tests for the enchanting service (U208-U211, U213): eligibility and generated items."""

import pytest

from items.enchanting import (
    ChoiceRequired,
    InvalidChoice,
    NameClash,
    NotEligible,
    Retired,
    eligible_bases,
    eligible_enchantments,
    eligible_for,
    generated_fields,
    generated_name,
    get_or_create_generated_item,
    is_generated,
    sync_generated_items,
)
from items.models import Item
from items.tests.factories import (
    ItemTagFactory,
    make_arrows,
    make_enchantment,
    make_generated_item,
)

pytestmark = [pytest.mark.story("U208"), pytest.mark.django_db]


def _item(club, name, **kw):
    defaults = {"value_cp": 100}
    defaults.update(kw)
    return Item.objects.create(club=club, name=name, **defaults)


def _tag(club, name):
    return ItemTagFactory.create(club=club, name=name)


@pytest.fixture
def mithral_tags(club):
    return {name: _tag(club, name) for name in ["armor", "metal", "medium", "heavy", "shield"]}


@pytest.fixture
def mithral(club, mithral_tags):
    """Mithral worked example: all armor+metal, any medium/heavy, none shield (U208)."""

    return make_enchantment(
        club,
        name_pattern="Mithral {base}",
        flat_cp=0,
        rarity="uncommon",
        require_all=[mithral_tags["armor"], mithral_tags["metal"]],
        require_any=[mithral_tags["medium"], mithral_tags["heavy"]],
        require_none=[mithral_tags["shield"]],
    )


# --- is_generated -----------------------------------------------------------


def test_is_generated(club):
    base = _item(club, "Longsword")
    enchantment = make_enchantment(club)
    assert is_generated(base) is False
    assert is_generated(make_generated_item(base, enchantment)) is True


# --- eligible_for -----------------------------------------------------------


def test_eligible_for_plain_base_and_enchantment(club):
    base = _item(club, "Longsword")
    enchantment = make_enchantment(club)
    assert eligible_for(base, enchantment) == []


def test_eligible_for_mithral_example(club, mithral, mithral_tags):
    plate = _item(club, "Plate armor")
    plate.tags.set([mithral_tags["armor"], mithral_tags["metal"], mithral_tags["heavy"]])
    assert eligible_for(plate, mithral) == []


def test_eligible_for_mithral_missing_required_tag(club, mithral, mithral_tags):
    leather = _item(club, "Leather armor")
    leather.tags.set([mithral_tags["armor"], mithral_tags["medium"]])
    reasons = eligible_for(leather, mithral)
    assert len(reasons) == 1
    assert "metal" in reasons[0]


def test_eligible_for_mithral_no_any_tag(club, mithral, mithral_tags):
    mail = _item(club, "Chain mail")
    mail.tags.set([mithral_tags["armor"], mithral_tags["metal"]])
    reasons = eligible_for(mail, mithral)
    assert any("medium" in r and "heavy" in r for r in reasons)


def test_eligible_for_mithral_forbidden_tag(club, mithral, mithral_tags):
    shield = _item(club, "Mithral shield")
    shield.tags.set(
        [
            mithral_tags["armor"],
            mithral_tags["metal"],
            mithral_tags["medium"],
            mithral_tags["shield"],
        ]
    )
    reasons = eligible_for(shield, mithral)
    assert any("shield" in r for r in reasons)


def test_eligible_for_empty_condition_lists_mean_no_limit(club):
    base = _item(club, "Rope")
    enchantment = make_enchantment(club)  # no require_* tags at all
    assert eligible_for(base, enchantment) == []


def test_eligible_for_refuses_magic_base(club):
    base = _item(club, "Flame Tongue", rarity="rare")
    enchantment = make_enchantment(club)
    reasons = eligible_for(base, enchantment)
    assert any("magic" in r.lower() for r in reasons)


def test_eligible_for_refuses_generated_base(club):
    base = _item(club, "Longsword")
    enchantment = make_enchantment(club)
    generated = make_generated_item(base, enchantment)
    reasons = eligible_for(generated, enchantment)
    assert any("one enchantment per item" in r for r in reasons)


def test_eligible_for_refuses_retired_base(club):
    base = _item(club, "Longsword", retired=True)
    enchantment = make_enchantment(club)
    assert any("retired" in r for r in eligible_for(base, enchantment))


def test_eligible_for_refuses_retired_enchantment(club):
    base = _item(club, "Longsword")
    enchantment = make_enchantment(club, retired=True)
    assert any("retired" in r for r in eligible_for(base, enchantment))


def test_eligible_for_refuses_container(club):
    base = _item(club, "Bag", is_container=True)
    enchantment = make_enchantment(club)
    assert any("container" in r for r in eligible_for(base, enchantment))


def test_eligible_for_refuses_other_club(club, other_club):
    base = _item(club, "Longsword")
    enchantment = make_enchantment(other_club)
    assert any("different clubs" in r for r in eligible_for(base, enchantment))


# --- queryset cross-checks --------------------------------------------------


def test_eligible_bases_and_enchantments_match_eligible_for(club, mithral, mithral_tags):
    bases = {
        "plate": _item(club, "Plate"),
        "leather": _item(club, "Leather"),
        "mail": _item(club, "Mail"),
        "shield": _item(club, "Shield"),
        "sword": _item(club, "Sword"),
        "rope": _item(club, "Rope"),
        "bag": _item(club, "Bag", is_container=True),
        "magic": _item(club, "Magic sword", rarity="rare"),
        "fine": _item(club, "Fine sword", rarity="fine"),
        "special": _item(club, "Heirloom", rarity="special"),
    }
    bases["plate"].tags.set([mithral_tags["armor"], mithral_tags["metal"], mithral_tags["heavy"]])
    bases["leather"].tags.set([mithral_tags["armor"], mithral_tags["medium"]])
    bases["mail"].tags.set([mithral_tags["armor"], mithral_tags["metal"]])
    bases["shield"].tags.set(
        [
            mithral_tags["armor"],
            mithral_tags["metal"],
            mithral_tags["medium"],
            mithral_tags["shield"],
        ]
    )
    bases["sword"].tags.set([mithral_tags["metal"], mithral_tags["medium"]])
    weapon = _tag(club, "weapon")
    plain = make_enchantment(club, name_pattern="{base} +2")
    weapons_only = make_enchantment(club, name_pattern="{base} of slaying", require_all=[weapon])
    armor_any = make_enchantment(
        club, name_pattern="{base} ward", require_any=[mithral_tags["armor"]]
    )
    no_shield = make_enchantment(
        club, name_pattern="{base} light", require_none=[mithral_tags["shield"]]
    )
    enchantments = [mithral, plain, weapons_only, armor_any, no_shield]
    bases["sword"].tags.add(weapon)

    for enchantment in enchantments:
        expected = {b for b in bases.values() if eligible_for(b, enchantment) == []}
        assert set(eligible_bases(club, enchantment)) == expected
    for base in bases.values():
        expected = {e for e in enchantments if eligible_for(base, e) == []}
        assert set(eligible_enchantments(base)) == expected


def test_eligible_enchantments_empty_for_non_plain_base(club):
    magic = _item(club, "Magic sword", rarity="rare")
    bag = _item(club, "Bag", is_container=True)
    retired = _item(club, "Old sword", retired=True)
    assert eligible_enchantments(magic).count() == 0
    assert eligible_enchantments(bag).count() == 0
    assert eligible_enchantments(retired).count() == 0


# --- generated item fields --------------------------------------------------


def test_generated_name_pattern_and_choice(club):
    base = _item(club, "Longsword")
    plus_one = make_enchantment(club, name_pattern="{base} +1")
    assert generated_name(base, plus_one) == "Longsword +1"
    armor = _item(club, "Armor")
    resistance = make_enchantment(
        club,
        name_pattern="{base} of Resistance",
        choice_label="Resistance type",
        choices=["Fire", "Cold"],
    )
    assert generated_name(armor, resistance, "Fire") == "Armor of Resistance (Fire)"


def test_generated_fields_value_normal_item(club):
    base = _item(club, "Longsword", value_cp=1500)
    enchantment = make_enchantment(club, flat_cp=100)
    fields = generated_fields(base, enchantment)
    assert fields["value_cp"] == 1600  # base plus flat amount (U209)


def test_generated_fields_value_stacked_bundle_per_unit(club):
    arrows = make_arrows(club)  # 100 cp per 20 arrows
    assert (arrows.value_cp, arrows.value_units) == (100, 20)
    enchantment = make_enchantment(club, flat_cp=5)  # 5 cp per arrow
    fields = generated_fields(arrows, enchantment)
    assert fields["value_cp"] == 100 + 5 * 20
    assert fields["is_stacked"] is True
    assert fields["unit_name"] == "arrow"
    assert fields["value_units"] == 20


def test_generated_fields_copy_weight_symbol_and_flags(club):
    base = _item(
        club,
        "Longsword",
        value_cp=1500,
        symbol="⚔️",
        weight_hundredth_lb=300,
        weight_units=1,
        no_starting_equipment=True,
        details="A knightly blade.",
    )
    enchantment = make_enchantment(club, flat_cp=100)
    fields = generated_fields(base, enchantment)
    assert fields["weight_hundredth_lb"] == 300
    assert fields["weight_units"] == 1
    assert fields["symbol"] == "⚔️"
    assert fields["no_starting_equipment"] is True
    assert fields["details"] == "A knightly blade."
    assert fields["is_container"] is False
    assert fields["retired"] is False
    assert fields["magic_type"] == ""
    assert fields["rarity"] == enchantment.rarity
    assert fields["enchantment_choice"] == ""


def test_generated_fields_merge_text_base_then_enchantment(club):
    base = _item(club, "Armor", description="A shirt.", gm_details="GM note.")
    enchantment = make_enchantment(club, description="It shimmers.", gm_details="Secret.")
    fields = generated_fields(base, enchantment)
    assert fields["description"] == "A shirt.\n\nIt shimmers."
    assert "traits" not in fields
    assert fields["gm_details"] == "GM note.\n\nSecret."
    # An empty enchantment part leaves the base text alone.
    plain = make_enchantment(club, name_pattern="{base} +2")
    assert generated_fields(base, plain)["description"] == "A shirt."


def test_generated_item_created_once_and_reused(club):
    base = _item(club, "Longsword", value_cp=1500)
    enchantment = make_enchantment(club, flat_cp=100)
    first = get_or_create_generated_item(base, enchantment)
    second = get_or_create_generated_item(base, enchantment)
    assert first.pk == second.pk
    assert (
        Item.objects.filter(base_item=base, enchantment=enchantment, enchantment_choice="").count()
        == 1
    )
    assert is_generated(first)
    assert first.name == "Longsword +1"
    assert first.value_cp == 1600
    assert first.rarity == "uncommon"


def test_generated_item_tags_inherit_add_and_remove(club):
    armor = _tag(club, "armor")
    metal = _tag(club, "metal")
    mithral = _tag(club, "mithral")
    base = _item(club, "Plate")
    base.tags.set([armor, metal])
    enchantment = make_enchantment(club, tags_added=[mithral], tags_removed=[metal])
    item = make_generated_item(base, enchantment)
    assert set(item.tags.all()) == {armor, mithral}


def test_generated_item_choice_stored_canonical(club):
    base = _item(club, "Armor")
    enchantment = make_enchantment(
        club,
        name_pattern="{base} of Resistance",
        choice_label="Resistance type",
        choices=["Fire", "Cold"],
    )
    item = get_or_create_generated_item(base, enchantment, choice="fire")
    assert item.enchantment_choice == "Fire"
    assert item.name == "Armor of Resistance (Fire)"
    again = get_or_create_generated_item(base, enchantment, choice="FIRE")
    assert again.pk == item.pk


def test_lost_race_returns_the_winner(club, monkeypatch):
    """A lookup that misses after the row exists still returns one row (U210)."""

    base = _item(club, "Longsword")
    enchantment = make_enchantment(club)
    winner = make_generated_item(base, enchantment)
    real_filter = Item.objects.filter
    missed = False

    def fake_filter(*args, **kwargs):
        nonlocal missed
        qs = real_filter(*args, **kwargs)
        if not missed and "base_item" in kwargs:
            missed = True
            return qs.none()
        return qs

    monkeypatch.setattr(Item.objects, "filter", fake_filter)
    item = get_or_create_generated_item(base, enchantment)
    assert item.pk == winner.pk
    assert Item.objects.filter(base_item=base, enchantment=enchantment).count() == 1


# --- refusals ---------------------------------------------------------------


def test_name_clash_with_hand_written_item_refused(club):
    _item(club, "Longsword +1")  # hand-written
    base = _item(club, "Longsword")
    enchantment = make_enchantment(club, name_pattern="{base} +1")
    with pytest.raises(NameClash, match="Longsword \\+1"):
        get_or_create_generated_item(base, enchantment)


def test_choice_required(club):
    base = _item(club, "Armor")
    enchantment = make_enchantment(
        club,
        name_pattern="{base} of Resistance",
        choice_label="Resistance type",
        choices=["Fire", "Cold"],
    )
    with pytest.raises(ChoiceRequired, match="Resistance type"):
        get_or_create_generated_item(base, enchantment)


def test_invalid_choice(club):
    base = _item(club, "Armor")
    enchantment = make_enchantment(
        club,
        name_pattern="{base} of Resistance",
        choice_label="Resistance type",
        choices=["Fire", "Cold"],
    )
    with pytest.raises(InvalidChoice, match="Lightning"):
        get_or_create_generated_item(base, enchantment, choice="Lightning")


def test_choice_on_enchantment_without_choices_refused(club):
    base = _item(club, "Longsword")
    enchantment = make_enchantment(club)
    with pytest.raises(InvalidChoice):
        get_or_create_generated_item(base, enchantment, choice="Fire")


def test_retired_base_refused(club):
    base = _item(club, "Longsword", retired=True)
    enchantment = make_enchantment(club)
    with pytest.raises(Retired, match="retired"):
        get_or_create_generated_item(base, enchantment)


def test_retired_enchantment_refused_even_for_existing_item(club):
    base = _item(club, "Longsword")
    enchantment = make_enchantment(club)
    item = make_generated_item(base, enchantment)
    enchantment.retired = True
    enchantment.save()
    with pytest.raises(Retired, match="retired"):
        get_or_create_generated_item(base, enchantment)
    assert Item.objects.filter(pk=item.pk).exists()  # held row stays


def test_not_eligible_carries_reasons(club):
    base = _item(club, "Flame Tongue", rarity="rare")
    enchantment = make_enchantment(club)
    with pytest.raises(NotEligible) as excinfo:
        get_or_create_generated_item(base, enchantment)
    assert excinfo.value.reasons
    assert any("magic" in r.lower() for r in excinfo.value.reasons)


def test_sync_generated_items_requires_an_argument(club):
    with pytest.raises(ValueError, match="needs a base item or an enchantment"):
        sync_generated_items()


@pytest.mark.story("U208")
def test_everyday_rarity_band_is_not_magic(club):
    longsword = _item(club, "Longsword", rarity="fine")
    plus_one = make_enchantment(club, name_pattern="{base} +1")
    assert eligible_for(longsword, plus_one) == []
    assert longsword in eligible_bases(club, plus_one)
    assert plus_one in eligible_enchantments(longsword)
    rare = _item(club, "Rare blade", rarity="rare")
    assert eligible_for(rare, plus_one) == ["Rare blade is a magic item (rarity rare)."]


@pytest.mark.story("U731")
def test_generated_item_copies_and_syncs_armor(club):
    base = _item(club, "Chain shirt", armor_base_ac=13, armor_dex="max2")
    item = make_generated_item(base, make_enchantment(club, flat_cp=100))
    assert (item.armor_base_ac, item.armor_dex, item.ac_bonus) == (13, "max2", None)
    base.armor_base_ac = 14
    base.ac_bonus = 1
    base.save()
    item.refresh_from_db()
    assert (item.armor_base_ac, item.ac_bonus) == (14, 1)
