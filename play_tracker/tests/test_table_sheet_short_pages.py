"""No table-sheet page holds only a line or two."""

import pytest

from play_tracker import printing
from play_tracker.tests import factories
from play_tracker.tracker import tracker_for
from spells.models import CharacterSpell, Spell

pytestmark = [pytest.mark.story("U1039"), pytest.mark.django_db]


def _sheet(hero):
    return printing.sheet_context(tracker_for(hero), None, character=hero)


def test_caster_without_spells_has_no_spell_page(club, character):
    sheet = _sheet(factories.wizard(club, character.owner))
    assert sheet["is_caster"]
    assert not sheet["spell_page"]
    assert sheet["slots"]
    assert sheet["pages"] == 2


def test_chosen_spell_brings_back_the_spell_page(club, character):
    hero = factories.wizard(club, character.owner)
    spell = Spell.objects.create(club=club, name="Light", level=0)
    CharacterSpell.objects.create(
        character=hero, spell=spell, source_key=f"class-{hero.class_option_id}", list="cantrip"
    )
    sheet = _sheet(hero)
    assert sheet["spell_page"]
    assert sheet["pages"] == 3


def test_feature_overflow_of_one_or_two_lines_stays_on_page_one(club, character):
    hero = factories.wizard(club, character.owner)
    seen = set()
    for i in range(14):
        factories.feature_with_uses(hero, "long", name=f"Technique {i:02d}")
        sheet = _sheet(hero)
        rows = sum(len(rows) for _, rows in sheet["feature_groups"])
        assert rows == i + 1 or sheet["feature_groups_more"]
        if not sheet["feature_groups_more"]:
            seen.add(len(sheet["note_lines"]))
    assert 5 in seen
    assert len(seen) > 1
    assert min(seen) >= 2
