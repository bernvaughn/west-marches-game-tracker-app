"""Tests for the Enchantment model contract (U207, U213)."""

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError

from items.models import Enchantment, Item
from items.tests.factories import make_enchantment, make_generated_item

pytestmark = [pytest.mark.story("U207"), pytest.mark.django_db]


def test_name_pattern_unique_per_club_case_insensitive(club):
    make_enchantment(club, name_pattern="{base} +1")
    with transaction.atomic():
        with pytest.raises(IntegrityError):
            make_enchantment(club, name_pattern="{BASE} +1")


def test_same_pattern_allowed_in_another_club(club, other_club):
    make_enchantment(club, name_pattern="{base} +1")
    make_enchantment(other_club, name_pattern="{base} +1")
    assert Enchantment.objects.for_club(club).count() == 1
    assert Enchantment.objects.for_club(other_club).count() == 1


def test_pattern_saved_trimmed(club):
    enchantment = make_enchantment(club, name_pattern="  {base} +1  ")
    assert enchantment.name_pattern == "{base} +1"


@pytest.mark.parametrize("pattern", ["+1", "{base} {base} +1", "{base}{base}"])
def test_clean_rejects_pattern_without_exactly_one_base(club, pattern):
    enchantment = Enchantment(club=club, name_pattern=pattern)
    with pytest.raises(ValidationError):
        enchantment.full_clean()


def test_clean_accepts_pattern_with_one_base(club):
    enchantment = Enchantment(club=club, name_pattern="Flame Tongue {base}")
    enchantment.full_clean()


def test_clean_rejects_blank_or_duplicate_choices(club):
    enchantment = Enchantment(
        club=club,
        name_pattern="{base} of Resistance",
        choice_label="Resistance type",
        choices=["Fire", ""],
    )
    with pytest.raises(ValidationError):
        enchantment.full_clean()
    enchantment.choices = ["Fire", "fire"]
    with pytest.raises(ValidationError):
        enchantment.full_clean()


def test_clean_requires_choice_label_when_choices_exist(club):
    enchantment = Enchantment(
        club=club, name_pattern="{base} of Resistance", choices=["Fire", "Cold"]
    )
    with pytest.raises(ValidationError):
        enchantment.full_clean()
    enchantment.choice_label = "Resistance type"
    enchantment.full_clean()


def test_item_check_constraint_rejects_base_without_enchantment(club):
    base = Item.objects.create(club=club, name="Longsword")
    with transaction.atomic():
        with pytest.raises(IntegrityError):
            Item.objects.create(club=club, name="Odd", base_item=base)


def test_item_check_constraint_rejects_enchantment_without_base(club):
    enchantment = make_enchantment(club)
    with transaction.atomic():
        with pytest.raises(IntegrityError):
            Item.objects.create(club=club, name="Odd", enchantment=enchantment)


def test_unique_constraint_rejects_duplicate_triple(club):
    base = Item.objects.create(club=club, name="Longsword")
    enchantment = make_enchantment(club)
    make_generated_item(base, enchantment)
    with transaction.atomic():
        with pytest.raises(IntegrityError):
            Item.objects.create(
                club=club,
                name="Longsword +1 copy",
                base_item=base,
                enchantment=enchantment,
            )


def test_unique_constraint_allows_a_different_choice(club):
    base = Item.objects.create(club=club, name="Armor")
    enchantment = make_enchantment(
        club,
        name_pattern="{base} of Resistance",
        choice_label="Resistance type",
        choices=["Fire", "Cold"],
    )
    fire = make_generated_item(base, enchantment, choice="Fire")
    cold = make_generated_item(base, enchantment, choice="Cold")
    assert fire.pk != cold.pk


def test_unique_constraint_allows_plain_items_with_same_shape(club):
    base = Item.objects.create(club=club, name="Longsword")
    enchantment = make_enchantment(club)
    make_generated_item(base, enchantment)
    # Plain items have no base, so the partial unique constraint does not apply.
    Item.objects.create(club=club, name="Another hand-written item")


def test_protect_on_deleting_a_base_in_use(club):
    base = Item.objects.create(club=club, name="Longsword")
    enchantment = make_enchantment(club)
    make_generated_item(base, enchantment)
    with pytest.raises(ProtectedError):
        base.delete()


def test_protect_on_deleting_an_enchantment_in_use(club):
    base = Item.objects.create(club=club, name="Longsword")
    enchantment = make_enchantment(club)
    make_generated_item(base, enchantment)
    with pytest.raises(ProtectedError):
        enchantment.delete()
