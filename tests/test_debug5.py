import pytest
from dataclasses import dataclass
from ledger.models import LedgerEntry
from ledger.services import Line, record
from player_characters.life import inventory_lock_reason
from player_characters.models import Character
from starting_equipment.models import StartingEquipmentTemplate, MagicEntitlement, MagicStartingSlot
from starting_equipment.services import claim_starting_equipment
from starting_equipment.magic import ensure_slots, request_item_for_slot
from shops.models import Shop, ShopStock, Rotation
from django.utils import timezone
from accounts.models import Membership
from character_options.models import CharacterClass
from items.tests.factories import make_container
from shops.selling import sell as shop_sell

pytestmark = [pytest.mark.django_db]

# Copy the fixture from the test file
@pytest.fixture
def lock_world_magic_request(club, player, item):
    """Magic request route: level 3, claimed regular, open magic slot."""
    owner = Membership.objects.get(user=player, club=club)
    fighter, _ = CharacterClass.objects.get_or_create(club=club, name="Fighter")

    template, _ = StartingEquipmentTemplate.objects.get_or_create(
        club=club, name="Default", defaults={"is_active": True}
    )
    MagicEntitlement.objects.create(
        template=template, min_level=2, max_level=4, rarity="common", count=1
    )

    c = Character.objects.create(
        club=club,
        owner=owner,
        name="MagicRequest",
        level=3,
        class_option=fighter,
        starting_equipment_claimed=True,
    )
    ensure_slots(c, template)
    slots = list(c.magic_slots.all())
    assert len(slots) == 1
    assert slots[0].state == MagicStartingSlot.State.OPEN
    assert slots[0].rarity == "common"

    def unlock():
        request_item_for_slot(slots[0], "Magic Sword", "A shiny sword", player)

    return c, unlock


def _prep_while_locked(character, actor, item):
    """Award 10000 cp, 10x item, 2 containers while locked."""
    # 10000 cp
    record(character, "award", [Line(coins=10000)], note="Test prep coins", actor=actor)
    # 10x item
    record(character, "award", [Line(item=item, quantity=10)], note="Test prep items", actor=actor)
    # 2 containers
    container1 = make_container(club=character.club, name="Container 1")
    container2 = make_container(club=character.club, name="Container 2")
    record(character, "award", [Line(item=container1, quantity=1)], note="Test prep container", actor=actor)
    record(character, "award", [Line(item=container2, quantity=1)], note="Test prep container", actor=actor)

def _do_shop_sell(character, actor, item):
    """Shop sell via shops.selling.sell."""
    shop = _make_open_shop(character.club)
    # Give the character the item first
    record(character, "award", [Line(item=item, quantity=5)], actor=actor)
    try:
        shop_sell(character, shop, item, 1, actor=actor)
        return Outcome(ok=True)
    except InventoryLocked as exc:
        return Outcome(ok=False, text=str(exc), url=exc.url)
    except Exception as exc:
        return Outcome(ok=False, text=f"Unexpected error: {exc}")

@dataclass(frozen=True)
class Outcome:
    ok: bool
    text: str = ""
    url: str = ""

def _make_open_shop(club, name="Test Shop"):
    shop = Shop.objects.create(club=club, name=name)
    rotation = Rotation.objects.create(club=club, name=f"{name} Rotation", open_date=timezone.localdate())
    shop.rotations.add(rotation)
    return shop

def test_debug5(lock_world_magic_request, club, player, item):
    """Debug test."""
    character, unlock = lock_world_magic_request
    
    print(f"Character: {character}")
    print(f"Lock reason before prep: {inventory_lock_reason(character)}")
    
    # Count before prep
    before_prep = LedgerEntry.objects.filter(character=character).count()
    print(f"Ledger entries before prep: {before_prep}")
    
    _prep_while_locked(character, player, item)
    
    after_prep = LedgerEntry.objects.filter(character=character).count()
    print(f"Ledger entries after prep: {after_prep}")
    
    # Count before action
    before_action = LedgerEntry.objects.filter(character=character).count()
    print(f"Ledger entries before action: {before_action}")
    
    # Try action
    outcome = _do_shop_sell(character, player, item)
    print(f"Outcome: {outcome}")
    
    after_action = LedgerEntry.objects.filter(character=character).count()
    print(f"Ledger entries after action: {after_action}")
