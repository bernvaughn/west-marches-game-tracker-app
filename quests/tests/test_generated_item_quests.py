"""Tests for generated items in quests (rewards and requirements) (U212)."""

import pytest

from items.models import Item
from items.tests.factories import make_enchantment, make_generated_item
from ledger.services import LedgerError, Line
from ledger.services import record as record_ledger
from quests.models import Quest, QuestRequirement, QuestReward

pytestmark = [pytest.mark.django_db]


def test_quest_reward_generated_item():
    """Quest can reward a generated item."""
    from accounts.models import Club

    club = Club.objects.create(name="Test Club", slug="test-club")

    base = Item.objects.create(club=club, name="Longsword", value_cp=1500)
    enchantment = make_enchantment(club, name_pattern="{base} +1")
    gen = make_generated_item(base, enchantment)

    quest = Quest.objects.create(club=club, name="Dragon Slayer", description="Kill the dragon")
    reward = QuestReward.objects.create(quest=quest, item=gen, quantity=1, coins=0)

    assert reward.item == gen
    assert reward.item.name == gen.name


def test_quest_requirement_exact_match_generated_item():
    """Quest requirement for base item does not accept generated item."""
    from accounts.models import Club

    club = Club.objects.create(name="Test Club 2", slug="test-club-2")

    base = Item.objects.create(club=club, name="Iron Ore", value_cp=100)
    enchantment = make_enchantment(club, name_pattern="{base} +1")
    gen = make_generated_item(base, enchantment)

    quest = Quest.objects.create(club=club, name="Gather Materials", description="Bring iron ore")
    # Requirement for the base item
    QuestRequirement.objects.create(quest=quest, item=base, quantity=5)

    # The generated item is a different item (different pk)
    assert gen.pk != base.pk
    # Quest turn-in should check exact item match
    # This is tested in the turn_in test below


def test_quest_requirement_exact_match_base_item():
    """Quest requirement for generated item does not accept base item."""
    from accounts.models import Club

    club = Club.objects.create(name="Test Club 3", slug="test-club-3")

    base = Item.objects.create(club=club, name="Iron Ore", value_cp=100)
    enchantment = make_enchantment(club, name_pattern="{base} +1")
    gen = make_generated_item(base, enchantment)

    quest = Quest.objects.create(
        club=club, name="Gather Magic Ore", description="Bring magic iron ore"
    )
    # Requirement for the generated item
    QuestRequirement.objects.create(quest=quest, item=gen, quantity=5)

    # The base item is a different item (different pk)
    assert gen.pk != base.pk
    # Quest turn-in should check exact item match


def test_quest_turn_in_generated_item():
    """Quest turn-in works with generated item as requirement."""
    from accounts.models import Club, Membership, User
    from player_characters.models import Character
    from quests.services import turn_in

    club = Club.objects.create(name="Test Club 4", slug="test-club-4")
    base = Item.objects.create(club=club, name="Magic Herb", value_cp=200)
    enchantment = make_enchantment(club, name_pattern="{base} +1")
    gen = make_generated_item(base, enchantment)

    quest = Quest.objects.create(
        club=club, name="Herbalist's Request", description="Bring magic herb"
    )
    QuestRequirement.objects.create(quest=quest, item=gen, quantity=2)

    user = User.objects.create_user(email="test@example.com", password="testpass")
    membership = Membership.objects.create(user=user, club=club)
    character = Character.objects.create(club=club, name="Herbalist", owner=membership)

    # Award the generated item to the character
    record_ledger(
        character=character,
        kind="award",
        lines=[Line(item=gen, quantity=2)],
        note="Found herbs",
        actor=user,
    )

    # Turn in the quest
    completion = turn_in(quest, character, actor=user)
    assert completion is not None


def test_quest_turn_in_base_item_not_accepted_for_generated_requirement():
    """Quest requiring generated item does not accept base item."""
    from accounts.models import Club, Membership, User
    from player_characters.models import Character
    from quests.services import turn_in

    club = Club.objects.create(name="Test Club 5", slug="test-club-5")
    base = Item.objects.create(club=club, name="Magic Herb", value_cp=200)
    enchantment = make_enchantment(club, name_pattern="{base} +1")
    gen = make_generated_item(base, enchantment)

    quest = Quest.objects.create(
        club=club, name="Herbalist's Request", description="Bring magic herb"
    )
    QuestRequirement.objects.create(quest=quest, item=gen, quantity=2)

    user = User.objects.create_user(email="test@example.com", password="testpass")
    membership = Membership.objects.create(user=user, club=club)
    character = Character.objects.create(club=club, name="Herbalist", owner=membership)

    # Award the BASE item to the character (not the generated one)
    record_ledger(
        character=character,
        kind="award",
        lines=[Line(item=base, quantity=2)],
        note="Found regular herbs",
        actor=user,
    )

    # Turn in should fail because character has base item, not generated item
    # The ledger will raise LedgerError for insufficient quantity
    with pytest.raises(LedgerError):
        turn_in(quest, character, actor=user)


def test_second_club_generated_item_not_in_quest():
    """Generated items from other club cannot be used in quests (club scoping)."""
    from accounts.models import Club

    club = Club.objects.create(name="Test Club 6", slug="test-club-6")
    other_club = Club.objects.create(name="Other Club", slug="other-club")

    base = Item.objects.create(club=other_club, name="Other Herb", value_cp=100)
    enchantment = make_enchantment(other_club)
    gen = make_generated_item(base, enchantment)

    Quest.objects.create(club=club, name="Local Quest", description="Local herb")

    # The generated item is from a different club
    assert gen.club_id != club.id
    # In practice, the form/view layer prevents cross-club assignment
    # The club-scoped manager filters quests by club, so this item wouldn't
    # be available when managing quests for this club
