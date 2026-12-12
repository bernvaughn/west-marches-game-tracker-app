"""Tests for generated items in player stalls (U212)."""

import pytest

from items.models import Item
from items.tests.factories import make_enchantment, make_generated_item
from ledger.services import Line
from ledger.services import record as record_ledger
from player_characters.models import JunkMark

pytestmark = [pytest.mark.django_db]


def test_stall_with_generated_item():
    """Player stall (character with shop_open) can sell a generated item."""
    from accounts.models import Club, Membership, User
    from player_characters.models import Character

    club = Club.objects.create(name="Test Club", slug="test-club")

    base = Item.objects.create(club=club, name="Longsword", value_cp=1500)
    enchantment = make_enchantment(club, name_pattern="{base} +1")
    gen = make_generated_item(base, enchantment)

    user = User.objects.create_user(email="seller@example.com", password="testpass")
    membership = Membership.objects.create(user=user, club=club)
    character = Character.objects.create(club=club, name="Merchant", owner=membership)
    character.shop_open = True
    character.save()

    # Give the character the generated item
    record_ledger(
        character=character,
        kind="award",
        lines=[Line(item=gen, quantity=1)],
        note="Crafted",
        actor=user,
    )

    # Mark as for sale (JunkMark)
    JunkMark.objects.create(character=character, item=gen, quantity=1)

    # Check the character has the item marked for sale
    assert character.shop_open
    assert JunkMark.objects.filter(character=character, item=gen).exists()


def test_available_item_ids_includes_generated_item():
    """available_item_ids includes generated items in open stalls."""
    from accounts.models import Club, Membership, User
    from items.availability import available_item_ids
    from player_characters.models import Character

    club = Club.objects.create(name="Test Club 2", slug="test-club-2")

    base = Item.objects.create(club=club, name="Potion", value_cp=500)
    enchantment = make_enchantment(club)
    gen = make_generated_item(base, enchantment)

    user = User.objects.create_user(email="seller@example.com", password="testpass")
    membership = Membership.objects.create(user=user, club=club)
    character = Character.objects.create(club=club, name="Merchant", owner=membership)
    character.shop_open = True
    character.save()

    record_ledger(
        character=character,
        kind="award",
        lines=[Line(item=gen, quantity=1)],
        note="Crafted",
        actor=user,
    )
    JunkMark.objects.create(character=character, item=gen, quantity=1)

    # Check available_item_ids
    from django.utils import timezone

    available = available_item_ids(club, timezone.localdate())
    assert gen.pk in available


def test_where_to_buy_includes_generated_item():
    """where_to_buy finds generated items in stalls."""
    from django.utils import timezone

    from accounts.models import Club, Membership, User
    from items.availability import where_to_buy
    from player_characters.models import Character

    club = Club.objects.create(name="Test Club 3", slug="test-club-3")

    base = Item.objects.create(club=club, name="Scroll", value_cp=300)
    enchantment = make_enchantment(club)
    gen = make_generated_item(base, enchantment)

    user = User.objects.create_user(email="seller@example.com", password="testpass")
    membership = Membership.objects.create(user=user, club=club)
    character = Character.objects.create(club=club, name="Merchant", owner=membership)
    character.shop_open = True
    character.save()

    record_ledger(
        character=character,
        kind="award",
        lines=[Line(item=gen, quantity=1)],
        note="Crafted",
        actor=user,
    )
    JunkMark.objects.create(character=character, item=gen, quantity=1)

    # Check where_to_buy
    offers = where_to_buy(club, gen, timezone.localdate(), user)
    assert len(offers.stalls) > 0
    assert any(s.character.pk == character.pk for s in offers.stalls)


def test_second_club_generated_item_not_in_stall():
    """Generated items from other club cannot be sold in stalls (ledger prevents)."""
    from accounts.models import Club, Membership, User
    from ledger.services import LedgerError
    from player_characters.models import Character

    club = Club.objects.create(name="Test Club 4", slug="test-club-4")
    other_club = Club.objects.create(name="Other Club", slug="other-club")

    base = Item.objects.create(club=other_club, name="Other Item", value_cp=100)
    enchantment = make_enchantment(other_club)
    gen = make_generated_item(base, enchantment)

    user = User.objects.create_user(email="seller@example.com", password="testpass")
    membership = Membership.objects.create(user=user, club=club)
    character = Character.objects.create(club=club, name="Merchant", owner=membership)
    character.shop_open = True
    character.save()

    # The ledger prevents cross-club items
    with pytest.raises(LedgerError, match="different clubs"):
        record_ledger(
            character=character,
            kind="award",
            lines=[Line(item=gen, quantity=1)],
            note="Crafted",
            actor=user,
        )

    # Verify the item is from a different club
    assert gen.club_id != club.id
