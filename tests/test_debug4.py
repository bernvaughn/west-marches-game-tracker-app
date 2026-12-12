import pytest
from ledger.services import Line, record
from player_characters.life import inventory_lock_reason
from starting_equipment.models import StartingEquipmentTemplate
from starting_equipment.services import claim_starting_equipment
from shops.models import Shop, ShopStock, Rotation
from django.utils import timezone

pytestmark = [pytest.mark.django_db]

# Copy the fixture from the test file
@pytest.fixture
def lock_world_claim(locked_character, club, player):
    """Regular claim route: locked_character (level 1, regular step open)."""
    def unlock():
        template = StartingEquipmentTemplate.objects.get(club=club, name="Default")
        print(f"  In unlock: template={template}, character={locked_character}")
        result = claim_starting_equipment(locked_character, template, player)
        print(f"  In unlock: result.entry={result.entry}, result.reasons={result.reasons}")
        print(f"  In unlock: after claim, claimed={locked_character.starting_equipment_claimed}")
    return locked_character, unlock

def test_debug4(request, locked_character, club, player, item):
    """Debug test using request.getfixturevalue."""
    print(f"Test function: locked_character={locked_character}, id={locked_character.pk}")
    route_fixture_name = "lock_world_claim"
    character, unlock = request.getfixturevalue(route_fixture_name)
    
    print(f"From fixture: character={character}, id={character.pk}")
    print(f"Lock reason before unlock: {inventory_lock_reason(character)}")
    
    unlock()
    
    character.refresh_from_db()
    print(f"Lock reason after unlock: {inventory_lock_reason(character)}")
    print(f"starting_equipment_claimed: {character.starting_equipment_claimed}")
    
    # Check if it's the same object
    print(f"Same object? {character is locked_character}")
