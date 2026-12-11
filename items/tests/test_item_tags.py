"""Tests for the item tag contract (U204)."""

import pytest
from django.db import IntegrityError, transaction

from items.models import Item, ItemTag
from items.tags import SRD_TAG_NAMES, seed_club_tags
from items.tests.factories import ItemTagFactory

pytestmark = pytest.mark.story("U204")


@pytest.mark.django_db
def test_case_insensitive_uniqueness_per_club(club):
    ItemTag.objects.create(club=club, name="Weapon")
    with transaction.atomic():
        with pytest.raises(IntegrityError):
            ItemTag.objects.create(club=club, name="weapon")


@pytest.mark.django_db
def test_same_name_allowed_in_two_clubs(club, other_club):
    ItemTag.objects.create(club=club, name="Weapon")
    ItemTag.objects.create(club=other_club, name="Weapon")
    assert ItemTag.objects.filter(club=club, name="Weapon").count() == 1
    assert ItemTag.objects.filter(club=other_club, name="Weapon").count() == 1


@pytest.mark.django_db
def test_name_saved_trimmed(club):
    tag = ItemTag.objects.create(club=club, name="  Weapon  ")
    assert tag.name == "Weapon"


@pytest.mark.django_db
def test_item_tags_add_remove_and_reverse(club):
    item = Item.objects.create(club=club, name="Longsword")
    tag = ItemTagFactory.create(club=club, name="weapon")
    item.tags.add(tag)
    assert tag in item.tags.all()
    assert item in tag.items.all()
    item.tags.remove(tag)
    assert tag not in item.tags.all()


@pytest.mark.django_db
def test_seed_club_tags_creates_all_ten(club):
    created = seed_club_tags(club)
    assert sorted(created) == sorted(SRD_TAG_NAMES)
    assert ItemTag.objects.filter(club=club).count() == 10


@pytest.mark.django_db
def test_seed_club_tags_idempotent(club):
    first = seed_club_tags(club)
    assert len(first) == 10
    second = seed_club_tags(club)
    assert second == []
    assert ItemTag.objects.filter(club=club).count() == 10


@pytest.mark.django_db
def test_seed_keeps_retired_and_renamed_srd_tag(club):
    ItemTag.objects.create(club=club, name="Weapon", retired=True)
    ItemTag.objects.create(club=club, name="Shield")
    created = seed_club_tags(club)
    assert "weapon" not in [c.lower() for c in created]
    assert "shield" not in [c.lower() for c in created]
    assert ItemTag.objects.filter(club=club).count() == 10


@pytest.mark.django_db
def test_seed_matches_case_insensitively(club):
    ItemTag.objects.create(club=club, name="WEAPON")
    created = seed_club_tags(club)
    assert "weapon" not in [c.lower() for c in created]
    assert ItemTag.objects.filter(club=club).count() == 10


@pytest.mark.django_db
def test_seed_does_not_touch_other_club(club, other_club):
    seed_club_tags(club)
    assert ItemTag.objects.filter(club=other_club).count() == 0


@pytest.mark.django_db
def test_factory_creates_unique_default_names(club):
    tag1 = ItemTagFactory.create(club)
    tag2 = ItemTagFactory.create(club)
    assert tag1.name != tag2.name


@pytest.mark.django_db
def test_factory_uses_given_name(club):
    tag = ItemTagFactory.create(club, name="custom")
    assert tag.name == "custom"
