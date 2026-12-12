"""Tests for generated items in picker search (U212)."""

import pytest

from items.models import Item
from items.picker import search_items as picker_search
from items.tests.factories import make_enchantment, make_generated_item

pytestmark = [pytest.mark.django_db]


def test_picker_search_finds_generated_item_by_name():
    """items.picker.search_items finds generated item by name."""
    from accounts.models import Club, Membership, User

    club = Club.objects.create(name="Test Club", slug="test-club")
    user = User.objects.create_user(email="test@example.com", password="testpass")
    membership = Membership.objects.create(user=user, club=club)

    base = Item.objects.create(club=club, name="Longsword", value_cp=1500)
    enchantment = make_enchantment(club, name_pattern="{base} +1")
    gen = make_generated_item(base, enchantment)

    results = picker_search(club, membership, "Longsword")
    found = any(r.pk == gen.pk for r in results)
    assert found


def test_picker_search_finds_generated_item_by_merged_traits():
    """items.picker.search_items finds generated item by merged traits."""
    from accounts.models import Club, Membership, User

    club = Club.objects.create(name="Test Club 2", slug="test-club-2")
    user = User.objects.create_user(email="test@example.com", password="testpass")
    membership = Membership.objects.create(user=user, club=club)

    base = Item.objects.create(club=club, name="Armor", value_cp=1000, traits="Heavy")
    enchantment = make_enchantment(club, traits="Magical")
    gen = make_generated_item(base, enchantment)

    results = picker_search(club, membership, "Magical")
    found = any(r.pk == gen.pk for r in results)
    assert found


def test_picker_search_finds_generated_item_by_merged_description():
    """items.picker.search_items finds generated item by merged description."""
    from accounts.models import Club, Membership, User

    club = Club.objects.create(name="Test Club 3", slug="test-club-3")
    user = User.objects.create_user(email="test@example.com", password="testpass")
    membership = Membership.objects.create(user=user, club=club)

    base = Item.objects.create(club=club, name="Potion", value_cp=500, description="Heals wounds")
    enchantment = make_enchantment(club, description="Glows brightly")
    gen = make_generated_item(base, enchantment)

    # Description search requires deep=True
    results = picker_search(club, membership, "Glows", deep=True)
    found = any(r.pk == gen.pk for r in results)
    assert found


def test_second_club_generated_item_not_in_picker():
    """Generated items from other club are not found by picker search."""
    from accounts.models import Club, Membership, User

    club = Club.objects.create(name="Test Club 4", slug="test-club-4")
    other_club = Club.objects.create(name="Other Club", slug="other-club")
    user = User.objects.create_user(email="test@example.com", password="testpass")
    membership = Membership.objects.create(user=user, club=club)

    base = Item.objects.create(club=other_club, name="Other Item", value_cp=100)
    enchantment = make_enchantment(other_club)
    gen = make_generated_item(base, enchantment)

    results = picker_search(club, membership, "Other Item")
    found = any(r.pk == gen.pk for r in results)
    assert not found
