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

def test_debug(locked_character, club, player, item):
    """Debug test."""
    print(f"Character: {locked_character}, level: {locked_character.level}, class_option: {locked_character.class_option}")
    print(f"starting_equipment_claimed: {locked_character.starting_equipment_claimed}")
    
    # Check template
    template = StartingEquipmentTemplate.objects.get(club=club, name="Default")
    print(f"Template: {template}, is_active: {template.is_active}")
    
    from starting_equipment.models import StartingEquipmentClassEntry
    entries = list(template.class_entries.all())
    print(f"Class entries: {entries}")
    for e in entries:
        print(f"  Entry: class_option={e.class_option}, min_level={e.min_level}, max_level={e.max_level}, coins_cp={e.coins_cp}")
    
    print(f"Lock reason before claim: {inventory_lock_reason(locked_character)}")
    
    result = claim_starting_equipment(locked_character, template, player)
    print(f"Claim result: entry={result.entry}, reasons={result.reasons}")
    
    locked_character.refresh_from_db()
    print(f"starting_equipment_claimed after claim: {locked_character.starting_equipment_claimed}")
    print(f"Lock reason after claim: {inventory_lock_reason(locked_character)}")
