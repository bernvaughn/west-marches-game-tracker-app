"""Tests for generated items in held value stats (U212)."""

import pytest

from items.models import Item
from items.tests.factories import make_enchantment, make_generated_item
from ledger.services import Line, record as record_ledger
from player_characters.stats import stats

pytestmark = [pytest.mark.django_db]


def test_stats_includes_generated_item_value():
    """Held value stats include generated items like any other item."""
    from accounts.models import Club, User, Membership
    from player_characters.models import Character
    club = Club.objects.create(name="Test Club", slug="test-club")

    base = Item.objects.create(club=club, name="Longsword", value_cp=1500)
    enchantment = make_enchantment(club, name_pattern="{base} +1", flat_cp=100)
    gen = make_generated_item(base, enchantment)

    user = User.objects.create_user(email="player@example.com", password="testpass")
    membership = Membership.objects.create(user=user, club=club)
    character = Character.objects.create(club=club, name="Hero", owner=membership)

    # Award the generated item
    record_ledger(
        character=character,
        kind="award",
        lines=[Line(item=gen, quantity=1)],
        note="Found",
        actor=user,
    )

    # Get stats
    result = stats(club)
    
    # Check that the character's held value includes the generated item
    char_stat = next(s for s in result["characters"] if s["character_id"] == character.pk)
    # Value should be gen.value_cp = 1600 (1500 + 100)
    assert char_stat["value_cp"] == 1600


def test_stats_generated_stacked_item_value():
    """Held value stats correctly calculate stacked generated item value."""
    from accounts.models import Club, User, Membership
    from player_characters.models import Character
    club = Club.objects.create(name="Test Club 2", slug="test-club-2")

    base = Item.objects.create(
        club=club,
        name="Arrows",
        value_cp=100,
        value_units=20,
        is_stacked=True,
        unit_name="arrow",
    )
    enchantment = make_enchantment(club, flat_cp=5)
    gen = make_generated_item(base, enchantment)
    # gen.value_cp = 200 (100 + 5*20)

    user = User.objects.create_user(email="player@example.com", password="testpass")
    membership = Membership.objects.create(user=user, club=club)
    character = Character.objects.create(club=club, name="Archer", owner=membership)

    # Award 40 arrows
    record_ledger(
        character=character,
        kind="award",
        lines=[Line(item=gen, quantity=40)],
        note="Bought",
        actor=user,
    )

    # Get stats
    result = stats(club)
    
    char_stat = next(s for s in result["characters"] if s["character_id"] == character.pk)
    # 40 arrows = 2 bundles * 200 cp = 400 cp
    assert char_stat["value_cp"] == 400


def test_stats_multiple_generated_items():
    """Stats correctly sum multiple different generated items."""
    from accounts.models import Club, User, Membership
    from player_characters.models import Character
    club = Club.objects.create(name="Test Club 3", slug="test-club-3")

    base1 = Item.objects.create(club=club, name="Sword", value_cp=1000)
    enchantment1 = make_enchantment(club, name_pattern="{base} +1", flat_cp=100)
    gen1 = make_generated_item(base1, enchantment1)  # 1100

    base2 = Item.objects.create(club=club, name="Shield", value_cp=2000)
    enchantment2 = make_enchantment(club, name_pattern="{base} +2", flat_cp=200)
    gen2 = make_generated_item(base2, enchantment2)  # 2200

    user = User.objects.create_user(email="player@example.com", password="testpass")
    membership = Membership.objects.create(user=user, club=club)
    character = Character.objects.create(club=club, name="Knight", owner=membership)

    record_ledger(
        character=character,
        kind="award",
        lines=[Line(item=gen1, quantity=1), Line(item=gen2, quantity=1)],
        note="Treasury",
        actor=user,
    )

    result = stats(club)
    char_stat = next(s for s in result["characters"] if s["character_id"] == character.pk)
    # 1100 + 2200 = 3300
    assert char_stat["value_cp"] == 3300


def test_stats_generated_item_weight():
    """Stats include generated item weight in carried weight."""
    from accounts.models import Club, User, Membership
    from player_characters.models import Character
    club = Club.objects.create(name="Test Club 4", slug="test-club-4")

    base = Item.objects.create(
        club=club,
        name="Heavy Armor",
        value_cp=1500,
        weight_hundredth_lb=5000,  # 50 lb
        weight_units=1,
    )
    enchantment = make_enchantment(club, flat_cp=100)
    gen = make_generated_item(base, enchantment)

    user = User.objects.create_user(email="player@example.com", password="testpass")
    membership = Membership.objects.create(user=user, club=club)
    character = Character.objects.create(club=club, name="Tank", owner=membership)

    record_ledger(
        character=character,
        kind="award",
        lines=[Line(item=gen, quantity=1)],
        note="Found",
        actor=user,
    )

    result = stats(club)
    char_stat = next(s for s in result["characters"] if s["character_id"] == character.pk)
    # Weight should be 5000 hundredths = 50 lb
    assert char_stat["weight_hundredth_lb"] == 5000