"""Tests for magic starting slots: ensure_slots behaviour."""

import pytest

from starting_equipment.magic import ensure_slots
from starting_equipment.models import MagicStartingSlot

pytestmark = pytest.mark.django_db


# ---------------------------------------------------------------------------
# ensure_slots per band - each test uses a fresh character
# ---------------------------------------------------------------------------


def test_ensure_slots_level_2(club, magic_template, player):
    """Level 2 gets one common slot."""
    owner = club.memberships.get(user=player)
    char = __import__("player_characters.models", fromlist=["Character"]).Character.objects.create(
        club=club,
        owner=owner,
        name="Level 2 Fighter",
        char_class="Fighter",
        level=2,
    )
    slots = ensure_slots(char, magic_template)
    assert len(slots) == 1
    assert slots[0].rarity == "common"
    assert slots[0].position == 1
    assert slots[0].state == MagicStartingSlot.State.OPEN


def test_ensure_slots_level_5(club, magic_template, player):
    """Level 5 gets common + uncommon."""
    owner = club.memberships.get(user=player)
    char = __import__("player_characters.models", fromlist=["Character"]).Character.objects.create(
        club=club,
        owner=owner,
        name="Level 5 Fighter",
        char_class="Fighter",
        level=5,
    )
    slots = ensure_slots(char, magic_template)
    rarities = {s.rarity for s in slots}
    assert rarities == {"common", "uncommon"}
    assert len(slots) == 2


def test_ensure_slots_level_11(club, magic_template, player):
    """Level 11 gets common x2 + uncommon x3 + rare x1."""
    owner = club.memberships.get(user=player)
    char = __import__("player_characters.models", fromlist=["Character"]).Character.objects.create(
        club=club,
        owner=owner,
        name="Level 11 Fighter",
        char_class="Fighter",
        level=11,
    )
    slots = ensure_slots(char, magic_template)
    from collections import Counter

    counts = Counter(s.rarity for s in slots)
    assert counts == {"common": 2, "uncommon": 3, "rare": 1}
    assert len(slots) == 6


def test_ensure_slots_level_17(club, magic_template, player):
    """Level 17 gets common x2 + uncommon x4 + rare x3 + very_rare x1."""
    owner = club.memberships.get(user=player)
    char = __import__("player_characters.models", fromlist=["Character"]).Character.objects.create(
        club=club,
        owner=owner,
        name="Level 17 Fighter",
        char_class="Fighter",
        level=17,
    )
    slots = ensure_slots(char, magic_template)
    from collections import Counter

    counts = Counter(s.rarity for s in slots)
    assert counts == {"common": 2, "uncommon": 4, "rare": 3, "very_rare": 1}
    assert len(slots) == 10


# ---------------------------------------------------------------------------
# Level 1, no rows, template None give none
# ---------------------------------------------------------------------------


def test_ensure_slots_level_1(club, magic_template, player):
    """Level 1 yields no slots."""
    owner = club.memberships.get(user=player)
    char = __import__("player_characters.models", fromlist=["Character"]).Character.objects.create(
        club=club,
        owner=owner,
        name="Level 1 Fighter",
        char_class="Fighter",
        level=1,
    )
    assert ensure_slots(char, magic_template) == []


def test_ensure_slots_no_entitlement_rows(club, template, player):
    """Template with no entitlement rows gives no slots."""
    owner = club.memberships.get(user=player)
    char = __import__("player_characters.models", fromlist=["Character"]).Character.objects.create(
        club=club,
        owner=owner,
        name="No Entitlement Fighter",
        char_class="Fighter",
        level=5,
    )
    assert ensure_slots(char, template) == []


def test_ensure_slots_none_template(club, player):
    """None template gives no slots."""
    owner = club.memberships.get(user=player)
    char = __import__("player_characters.models", fromlist=["Character"]).Character.objects.create(
        club=club,
        owner=owner,
        name="No Template Fighter",
        char_class="Fighter",
        level=5,
    )
    assert ensure_slots(char, None) == []


# ---------------------------------------------------------------------------
# Idempotent: second call and level-up leave slots unchanged
# ---------------------------------------------------------------------------


def test_ensure_slots_second_call_no_duplicates(club, magic_template, player, make_slot):
    """Second call returns existing slots without creating duplicates."""
    owner = club.memberships.get(user=player)
    char = __import__("player_characters.models", fromlist=["Character"]).Character.objects.create(
        club=club,
        owner=owner,
        name="Idempotent Fighter",
        char_class="Fighter",
        level=5,
    )
    first = ensure_slots(char, magic_template)
    count = len(first)
    second = ensure_slots(char, magic_template)
    assert len(second) == count
    assert {s.pk for s in second} == {s.pk for s in first}
    assert MagicStartingSlot.objects.filter(character=char).count() == count


def test_ensure_slots_level_up_leaves_slots_unchanged(club, magic_template, player):
    """Slots made at level 5 stay fixed after character reaches level 11."""
    owner = club.memberships.get(user=player)
    char = __import__("player_characters.models", fromlist=["Character"]).Character.objects.create(
        club=club,
        owner=owner,
        name="Level Up Fighter",
        char_class="Fighter",
        level=5,
    )
    first = ensure_slots(char, magic_template)
    char.level = 11
    char.save(update_fields=["level"])
    second = ensure_slots(char, magic_template)
    assert len(second) == len(first)
    assert {s.pk for s in second} == {s.pk for s in first}


def test_ensure_slots_entitlement_edit_leaves_slots_unchanged(club, magic_template, player):
    """Slots made at level 5 stay fixed after entitlement table is edited."""
    owner = club.memberships.get(user=player)
    char = __import__("player_characters.models", fromlist=["Character"]).Character.objects.create(
        club=club,
        owner=owner,
        name="Edit Fighter",
        char_class="Fighter",
        level=5,
    )
    first = ensure_slots(char, magic_template)
    from starting_equipment.models import MagicEntitlement

    MagicEntitlement.objects.filter(
        template=magic_template, min_level=5, max_level=10, rarity="common"
    ).update(count=5)
    second = ensure_slots(char, magic_template)
    assert len(second) == len(first)
    assert {s.pk for s in second} == {s.pk for s in first}
