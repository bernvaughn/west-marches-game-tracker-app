"""Starting gear for a multiclass character comes from the first class."""

import pytest

from player_characters.models import CharacterAddedClass
from starting_equipment.models import StartingEquipmentClassEntry
from starting_equipment.services import _matched_entries


@pytest.mark.django_db
@pytest.mark.story("U359")
def test_first_class_gear_at_total_level(
    template, character, class_option_fighter, class_option_wizard
):
    fighter_entry = StartingEquipmentClassEntry.objects.create(
        template=template, class_option=class_option_fighter, min_level=5, max_level=5
    )
    StartingEquipmentClassEntry.objects.create(
        template=template, class_option=class_option_wizard, min_level=1, max_level=5
    )
    character.class_option = class_option_fighter
    character.level = 5
    character.save()
    CharacterAddedClass.objects.create(
        character=character, character_class=class_option_wizard, levels=1, position=1
    )
    class_entry, _ = _matched_entries(character, template)
    assert class_entry == fighter_entry
