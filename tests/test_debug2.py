import pytest
from ledger.services import Line, record
from player_characters.life import inventory_lock_reason
from starting_equipment.models import StartingEquipmentTemplate
from starting_equipment.services import claim_starting_equipment
from shops.models import Shop, ShopStock, Rotation
from django.utils import timezone

pytestmark = [pytest.mark.django_db]

def _make_open_shop(club, name="Test Shop"):
    shop = Shop.objects.create(club=club, name=name)
    rotation = Rotation.objects.create(club=club, name=f"{name} Rotation", open_date=timezone.localdate())
    shop.rotations.add(rotation)
    return shop

# Copy the fixture from the test file
@pytest.fixture
def lock_world_claim(locked_character, club, player):
    """Regular claim route: locked_character (level 1, regular step open)."""
    def unlock():
        template = StartingEquipmentTemplate.objects.get(club=club, name="Default")
        claim_starting_equipment(locked_character, template, player)
    return locked_character, unlock

def test_debug2(request, locked_character, club, player, item):
    """Debug test using request.getfixturevalue."""
    route_fixture_name = "lock_world_claim"
    character, unlock = request.getfixturevalue(route_fixture_name)
    
    print(f"Character from fixture: {character}")
    print(f"Lock reason before unlock: {inventory_lock_reason(character)}")
    
    unlock()
    
    print(f"Lock reason after unlock: {inventory_lock_reason(character)}")
    print(f"starting_equipment_claimed: {character.starting_equipment_claimed}")
