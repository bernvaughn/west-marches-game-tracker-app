import pytest

from accounts.models import Club
from items.enchanting import eligible_for
from items.enchantment_seed import (
    EXAMPLE_ENCHANTMENTS,
    EnchantmentSeedResult,
    seed_club_enchantments,
)
from items.models import Enchantment, Item, ItemTag

pytestmark = pytest.mark.django_db


def _make_club(slug="testclub"):
    return Club.objects.create(slug=slug, name=slug.title())


def test_example_enchantments_count():
    assert len(EXAMPLE_ENCHANTMENTS) == 13


def test_each_example_enchantment_passes_full_clean():
    club = _make_club("cleanclub")
    for ex in EXAMPLE_ENCHANTMENTS:
        e = Enchantment(
            club=club,
            name_pattern=ex.name_pattern,
            flat_cp=ex.flat_cp,
            rarity=ex.rarity,
            cannot_be_removed=ex.cannot_be_removed,
            choice_label=ex.choice_label,
            choices=list(ex.choices),
        )
        e.full_clean()  # must not raise


def test_seed_creates_all_rows_and_tags():
    club = _make_club()
    result = seed_club_enchantments(club)

    assert isinstance(result, EnchantmentSeedResult)
    assert len(result.enchantments_created) == 13
    assert result.already_present == []
    assert set(result.enchantments_created) == {ex.name_pattern for ex in EXAMPLE_ENCHANTMENTS}

    expected_tags = {
        "+1",
        "+2",
        "+3",
        "mithral",
        "adamantine",
        "warning",
        "flame_tongue",
        "wounding",
        "vicious",
        "giant_slayer",
        "dragon_slayer",
        "resistance",
        "cursed",
    }
    assert expected_tags.issubset(set(result.tags_created))
    # SRD tags are seeded too.
    assert {"weapon", "armor", "metal", "shield", "ammunition"}.issubset(
        set(ItemTag.objects.filter(club=club).values_list("name", flat=True))
    )


def test_seed_sets_conditions_and_flags():
    club = _make_club()
    seed_club_enchantments(club)

    berserker = Enchantment.objects.get(club=club, name_pattern="{base} of the Berserker")
    assert berserker.cannot_be_removed is True
    assert {t.name for t in berserker.require_all.all()} == {"weapon"}

    resistance = Enchantment.objects.get(club=club, name_pattern="{base} of Resistance")
    assert resistance.choice_label == "Resistance type"
    assert set(resistance.choices) == {
        "Acid",
        "Cold",
        "Fire",
        "Force",
        "Lightning",
        "Necrotic",
        "Poison",
        "Psychic",
        "Radiant",
        "Thunder",
    }

    mithral = Enchantment.objects.get(club=club, name_pattern="Mithral {base}")
    assert {t.name for t in mithral.tags_removed.all()} == {"metal"}
    assert {t.name for t in mithral.require_all.all()} == {"armor", "metal"}
    assert {t.name for t in mithral.require_any.all()} == {"medium", "heavy"}
    assert {t.name for t in mithral.require_none.all()} == {"shield"}


def test_seed_idempotent():
    club = _make_club()
    first = seed_club_enchantments(club)
    second = seed_club_enchantments(club)
    assert len(first.enchantments_created) == 13
    assert second.enchantments_created == []
    assert len(second.already_present) == 13
    assert second.tags_created == []


def test_admin_enchantment_not_edited_or_removed():
    club = _make_club()
    # Admin creates an enchantment with the same pattern in a different case.
    admin = Enchantment.objects.create(
        club=club,
        name_pattern="{BASE} +1",
        flat_cp=1,
        rarity="common",
    )
    result = seed_club_enchantments(club)
    assert "{base} +1" not in result.enchantments_created
    assert "{base} +1" in result.already_present
    admin.refresh_from_db()
    assert admin.flat_cp == 1  # unchanged
    assert admin.rarity == "common"


def test_retired_enchantment_not_recreated():
    club = _make_club()
    retired = Enchantment.objects.create(
        club=club,
        name_pattern="{base} +1",
        flat_cp=1,
        rarity="common",
        retired=True,
    )
    result = seed_club_enchantments(club)
    assert "{base} +1" in result.already_present
    assert "{base} +1" not in result.enchantments_created
    assert Enchantment.objects.filter(club=club, name_pattern__iexact="{base} +1").count() == 1
    retired.refresh_from_db()
    assert retired.retired is True


def test_existing_tag_not_duplicated_or_renamed():
    club = _make_club()
    # Admin has a retired "metal" tag; the seeder must reuse it, not duplicate.
    ItemTag.objects.create(club=club, name="metal", retired=True)
    result = seed_club_enchantments(club)
    assert "metal" not in result.tags_created
    assert ItemTag.objects.filter(club=club, name__iexact="metal").count() == 1
    mithral = Enchantment.objects.get(club=club, name_pattern="Mithral {base}")
    # The retired metal tag is still attached as a required tag.
    assert mithral.require_all.filter(name__iexact="metal").exists()


def test_club_scoping():
    club1 = _make_club("club-one")
    club2 = _make_club("club-two")
    seed_club_enchantments(club1)
    assert Enchantment.objects.filter(club=club2).count() == 0
    assert ItemTag.objects.filter(club=club2).count() == 0


def test_integration_eligibility():
    club = _make_club()
    seed_club_enchantments(club)
    longsword = Item.objects.create(club=club, name="Longsword", value_cp=1500)
    longsword.tags.set(ItemTag.objects.filter(club=club, name__in=["weapon", "metal"]))
    plus_one = Enchantment.objects.get(club=club, name_pattern="{base} +1")
    assert eligible_for(longsword, plus_one) == []
    # A non-weapon item is not eligible for +1 (require_any weapon/armor/shield/ammunition).
    rock = Item.objects.create(club=club, name="Rock", value_cp=0)
    assert eligible_for(rock, plus_one) != []


@pytest.mark.story("U391")
def test_seed_bonus_enchantment_prices():
    club = _make_club("priceclub")
    seed_club_enchantments(club)
    prices = dict(Enchantment.objects.filter(club=club).values_list("name_pattern", "flat_cp"))
    assert prices["{base} +1"] == 40_000
    assert prices["{base} +2"] == 150_000
    assert prices["{base} +3"] == 600_000
    assert prices["{base} of the Berserker"] == 200_000
