"""The move of a stored Perception bonus into the passive Perception adjustment.

The code under test is the frozen copy inside migration 0004. Each case gives the delta
that the live effect engine gave when the copy was made.
"""

import ast
import importlib
import sys
from pathlib import Path

import pytest
from django.apps import apps
from django.utils import timezone

from character_ac.tests.factories import give, make_armor, mark, set_method
from character_build.models import (
    CharacterChoice,
    NumberAdjustment,
    NumberAdjustmentChange,
    ProficiencyMark,
)
from character_build.tests import effect_factories as factories
from character_options.models import CharacterClass, Feat, OptionFeature, Subclass
from player_characters.models import Character, CharacterAddedClass

pytestmark = [pytest.mark.story("U714"), pytest.mark.django_db]

MIGRATION = "character_build.migrations.0004_move_perception_bonus"
mover = importlib.import_module(MIGRATION)


def move_one(character):
    return mover.move_stored_bonus(apps, character)


def move_all():
    return mover.move_all(apps)


@pytest.fixture
def hero(club, character):
    fighter = CharacterClass.objects.create(club=club, name="Fighter")
    slot = OptionFeature.objects.create(
        club=club,
        character_class=fighter,
        name="Feat slot",
        level=1,
        choice_kind="feat",
        choice_count=1,
    )
    character.class_option = fighter
    character.level = 1
    character.wisdom = 10
    character.perception_bonus = 5
    character.save()
    character.fighter = fighter
    character.slot_feature = slot
    return character


def total(character):
    from character_build import numbers

    return numbers.sheet_number(character, "passive_perception").total


def adjustment(character):
    return NumberAdjustment.objects.filter(character=character, target="passive_perception")


def history(character):
    return list(NumberAdjustmentChange.objects.filter(character=character))


def test_a_bonus_the_worked_value_lacks_becomes_an_adjustment(hero):
    assert total(hero) == 10
    assert move_one(hero) == 5
    row = adjustment(hero).get()
    assert (row.amount, row.note, row.by) == (5, mover.NOTE, None)
    assert total(hero) == 15
    (change,) = history(hero)
    assert (change.action, change.new_amount, change.by) == ("set", 5, None)


def test_a_bonus_that_matches_moves_nothing(hero):
    Character.objects.filter(pk=hero.pk).update(perception_bonus=0)
    hero.refresh_from_db()
    assert move_one(hero) == 0
    assert not adjustment(hero).exists()
    assert history(hero) == []


def test_a_blank_bonus_moves_nothing(hero):
    Character.objects.filter(pk=hero.pk).update(perception_bonus=None)
    hero.refresh_from_db()
    assert move_one(hero) is None
    assert history(hero) == []


def test_a_blank_wisdom_moves_nothing(hero):
    Character.objects.filter(pk=hero.pk).update(wisdom=None)
    hero.refresh_from_db()
    assert move_one(hero) is None
    assert not adjustment(hero).exists()
    assert move_all()["skipped_blank"] == 1


def test_an_existing_adjustment_that_cancels_is_cleared(hero):
    NumberAdjustment.objects.create(character=hero, target="passive_perception", amount=2)
    Character.objects.filter(pk=hero.pk).update(perception_bonus=-2)
    hero.refresh_from_db()
    assert move_one(hero) == -2
    assert not adjustment(hero).exists()
    change = history(hero)[-1]
    assert (change.action, change.old_amount, change.new_amount) == ("cleared", 2, None)
    assert total(hero) == 10


def test_an_existing_adjustment_changes_by_the_delta(hero):
    NumberAdjustment.objects.create(character=hero, target="passive_perception", amount=1)
    Character.objects.filter(pk=hero.pk).update(perception_bonus=3)
    hero.refresh_from_db()
    assert move_one(hero) == 3
    assert adjustment(hero).get().amount == 4
    assert total(hero) == 14
    change = history(hero)[-1]
    assert (change.action, change.old_amount, change.new_amount) == ("changed", 1, 4)


def test_an_adjustment_out_of_range_is_skipped(hero):
    Character.objects.filter(pk=hero.pk).update(perception_bonus=120)
    hero.refresh_from_db()
    assert move_one(hero) is None
    assert not adjustment(hero).exists()
    assert move_all()["skipped_range"] == 1


def test_an_older_pick_is_absorbed_by_the_delta(club, hero):
    CharacterChoice.objects.create(
        character=hero,
        feature=hero.slot_feature,
        slot=0,
        feat=factories.observant(club),
        pre_automation=True,
    )
    Character.objects.filter(pk=hero.pk).update(perception_bonus=8)
    hero.refresh_from_db()
    assert total(hero) == 15
    assert move_one(hero) == 3
    assert adjustment(hero).get().amount == 3
    assert total(hero) == 18


def test_move_all_counts_and_is_repeatable(club, hero):
    other = Character.objects.create(
        club=club, owner=hero.owner, name="Gone", level=1, wisdom=10, perception_bonus=0
    )
    archived = Character.objects.create(
        club=club,
        owner=hero.owner,
        name="Old",
        level=1,
        wisdom=10,
        perception_bonus=2,
        archived_at=timezone.now(),
    )
    counts = move_all()
    assert counts == {"moved": 2, "unchanged": 1, "skipped_blank": 0, "skipped_range": 0}
    assert total(archived) == 12
    assert total(other) == 10
    again = move_all()
    assert again["moved"] == 0
    assert len(history(hero)) == 1


def test_the_migration_imports_only_django_and_the_standard_library():
    source = Path(sys.modules[MIGRATION].__file__).read_text()
    names = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, "a relative import reaches app code"
            names.add(node.module.split(".")[0])
    assert names <= {"collections", "django"}, names


# --- Cases that cover the effect engine --------------------------------------------------
# Each case is (setup, delta). The hero is a level 1 Fighter with Wisdom 10, a stored
# bonus of 5 and a hand-entered ability score method, unless the setup changes that.


def stats(hero, **fields):
    Character.objects.filter(pk=hero.pk).update(**fields)
    hero.refresh_from_db()


def feature(hero, effects=None, **kw):
    kw.setdefault("character_class", hero.fighter)
    kw.setdefault("level", 1)
    return OptionFeature.objects.create(
        club=hero.club, name=kw.pop("name", "Trait"), effects=effects or [], **kw
    )


def passive(amount="fixed", value=0, **kw):
    return {"target": "passive_perception", "amount": amount, "value": value, **kw}


def skill(key="perception", amount="fixed", value=0, **kw):
    return {"target": "skill", "key": key, "amount": amount, "value": value, **kw}


def wisdom(amount="fixed", value=0, **kw):
    return {"target": "ability", "key": "wisdom", "amount": amount, "value": value, **kw}


def pick(hero, **kw):
    kw.setdefault("feature", hero.slot_feature)
    return CharacterChoice.objects.create(character=hero, **kw)


def new_feat(hero, effects, name="Gift"):
    return Feat.objects.create(club=hero.club, name=name, category="general", effects=effects)


def expertise_pick(hero):
    stats(hero, level=5, wisdom=14, perception_bonus=10)
    slot = feature(hero, choice_kind="expertise", choice_count=1)
    pick(hero, feature=slot, skill="perception")


def proficiency_mark(hero, level="proficient", bonus=6):
    stats(hero, wisdom=14, perception_bonus=bonus)
    ProficiencyMark.objects.create(character=hero, kind="skill", key="perception", level=level)


def skill_pick(hero):
    stats(hero, wisdom=14, perception_bonus=6)
    slot = feature(hero, choice_kind="skill", choice_count=1)
    pick(hero, feature=slot, skill="perception")


def granted_proficiency(hero):
    feature(hero, grants_skills=["perception"])


def proficiency_effect(hero):
    stats(hero, wisdom=14, perception_bonus=6)
    feature(hero, [skill(amount="proficient")])


def expertise_effect(hero):
    stats(hero, level=5, wisdom=14, perception_bonus=10)
    feature(hero, [skill(amount="expertise")])


def other_skill_proficiency(hero):
    feature(hero, [skill("stealth", "proficient")], grants_skills=["stealth"])


def computed_wisdom(hero, effects):
    stats(hero, ability_method="array")
    feature(hero, effects)


def granted_wisdom_on_hand_scores(hero):
    feature(hero, [wisdom(value=2)])


def new_wisdom_pick_on_hand_scores(hero):
    slot_feat = new_feat(hero, [wisdom(value=2)])
    pick(hero, feat=slot_feat)


def old_wisdom_pick_on_hand_scores(hero):
    slot_feat = new_feat(hero, [wisdom(value=2)])
    pick(hero, feat=slot_feat, pre_automation=True)


def choice_on_perception(hero):
    feature(
        hero,
        [
            skill(
                "choice",
                value=2,
                id="a",
                choose={"count": 1, "from": ["perception", "stealth"], "same_max": 1},
            )
        ],
    )


def chosen_perception(hero):
    choice_on_perception(hero)
    trait = OptionFeature.objects.get(club=hero.club, name="Trait")
    pick(hero, feature=trait, parts={"a": ["perception"]})


def chosen_other_skill(hero):
    choice_on_perception(hero)
    trait = OptionFeature.objects.get(club=hero.club, name="Trait")
    pick(hero, feature=trait, parts={"a": ["stealth"]})


def choice_without_parts(hero):
    choice_on_perception(hero)


def granted_passive(hero):
    feature(hero, [passive(value=3)])


def new_passive_pick(hero):
    pick(hero, feat=new_feat(hero, [passive(value=5)]))


def per_class_levels(hero):
    stats(hero, level=5, perception_bonus=8)
    wizard = CharacterClass.objects.create(club=hero.club, name="Wizard")
    CharacterAddedClass.objects.create(character=hero, character_class=wizard, levels=2)
    effect = skill(amount="per_class_level", value=1)
    feature(hero, [effect], name="Fighter trait")
    feature(hero, [effect], name="Wizard trait", character_class=wizard)


def per_level_and_proficiency(hero):
    stats(hero, level=5, perception_bonus=8)
    feature(hero, [skill(amount="per_level", value=1), skill(amount="proficiency")])


def ability_modifier_effect(hero):
    stats(hero, wisdom=14, perception_bonus=8)
    feature(hero, [skill(amount="ability_mod", ability="wisdom")])


def blank_ability_modifier_effect(hero):
    stats(hero, wisdom=14, perception_bonus=8, charisma=None)
    feature(hero, [skill(amount="ability_mod", ability="charisma")])


def subclass_feature(hero, level=1, chosen=True):
    sub_slot = feature(hero, choice_kind="subclass", choice_count=1)
    subclass = Subclass.objects.create(club=hero.club, character_class=hero.fighter, name="Champ")
    feature(hero, [passive(value=2)], character_class=None, subclass=subclass, level=level)
    if chosen:
        pick(hero, feature=sub_slot, subclass=subclass)


def archived_feature(hero):
    feature(hero, [passive(value=4)], is_active=False)


def edition_2014_feature(hero):
    feature(hero, [passive(value=4)], edition="2014")


def edition_2014_character(hero):
    stats(hero, rules_edition="2014")
    feature(hero, [passive(value=4)], edition="2014")


def wisdom_and_perception_adjustments(hero):
    stats(hero, wisdom=12)
    NumberAdjustment.objects.create(
        character=hero, target="ability", key="wisdom", amount=2, note="Ring"
    )
    NumberAdjustment.objects.create(
        character=hero, target="skill", key="perception", amount=1, note="Item"
    )


def passive_condition(hero):
    feature(hero, [passive(value=2, condition="no_armor")])


def worked_without_armor(hero):
    passive_condition(hero)
    set_method(hero, "worked")


def worked_with_armor(hero):
    passive_condition(hero)
    set_method(hero, "worked")
    plate = make_armor(hero.club, "Plate", 18, "none")
    give(hero, plate)
    mark(hero, plate, "armor")


def worked_with_unheld_armor(hero):
    passive_condition(hero)
    set_method(hero, "worked")
    mark(hero, make_armor(hero.club, "Plate", 18, "none"), "armor")


def worked_armor_condition(hero):
    feature(hero, [passive(value=2, condition="armor")])
    set_method(hero, "worked")
    plate = make_armor(hero.club, "Plate", 18, "none")
    give(hero, plate)
    mark(hero, plate, "armor")


def role_added_on_first_class(hero):
    feature(hero, [passive(value=2)], class_role="added")


def role_first_on_first_class(hero):
    feature(hero, [passive(value=2)], class_role="first")


def feature_above_level(hero):
    feature(hero, [passive(value=2)], level=2)


def advantage_line(hero):
    feature(hero, [passive("advantage")])


def capped_wisdom(hero):
    computed_wisdom(hero, [wisdom(value=4, cap=11)])


def wisdom_pick_choice(hero):
    stats(hero, ability_method="array")
    feature(
        hero,
        [
            {
                "id": "b",
                "target": "ability",
                "key": "choice",
                "choose": {"count": 2, "from": [], "same_max": 2},
                "amount": "fixed",
                "value": 1,
                "cap": 20,
            }
        ],
    )
    trait = OptionFeature.objects.get(club=hero.club, name="Trait")
    pick(hero, feature=trait, parts={"b": ["wisdom", "wisdom"]})


CASES = {
    "expertise_pick": (expertise_pick, 2),
    "proficiency_mark": (proficiency_mark, 2),
    "expertise_mark": (lambda h: proficiency_mark(h, "expertise", 6), 0),
    "skill_pick": (skill_pick, 2),
    "granted_proficiency": (granted_proficiency, 3),
    "proficiency_effect": (proficiency_effect, 2),
    "expertise_effect": (expertise_effect, 2),
    "other_skill_proficiency": (other_skill_proficiency, 5),
    "fixed_wisdom_effect": (lambda h: computed_wisdom(h, [wisdom(value=2)]), 4),
    "capped_wisdom_effect": (capped_wisdom, 5),
    "wisdom_choice_parts": (wisdom_pick_choice, 4),
    "granted_wisdom_on_hand_scores": (granted_wisdom_on_hand_scores, 5),
    "new_wisdom_pick_on_hand_scores": (new_wisdom_pick_on_hand_scores, 4),
    "old_wisdom_pick_on_hand_scores": (old_wisdom_pick_on_hand_scores, 5),
    "chosen_perception": (chosen_perception, 3),
    "chosen_other_skill": (chosen_other_skill, 5),
    "choice_without_parts": (choice_without_parts, 5),
    "granted_passive": (granted_passive, 2),
    "new_passive_pick": (new_passive_pick, 5),
    "per_class_levels": (per_class_levels, 3),
    "per_level_and_proficiency": (per_level_and_proficiency, 0),
    "ability_modifier_effect": (ability_modifier_effect, 4),
    "blank_ability_modifier_effect": (blank_ability_modifier_effect, None),
    "subclass_feature": (subclass_feature, 3),
    "subclass_not_chosen": (lambda h: subclass_feature(h, chosen=False), 5),
    "subclass_feature_above_level": (lambda h: subclass_feature(h, level=2), 5),
    "archived_feature": (archived_feature, 5),
    "edition_2014_feature_in_2024_club": (edition_2014_feature, 5),
    "edition_2014_character": (edition_2014_character, 1),
    "wisdom_and_perception_adjustments": (wisdom_and_perception_adjustments, 2),
    "condition_with_no_worn_state": (passive_condition, 5),
    "condition_worked_without_armor": (worked_without_armor, 3),
    "condition_worked_with_armor": (worked_with_armor, 5),
    "condition_worked_with_unheld_armor": (worked_with_unheld_armor, 3),
    "armor_condition_worked_with_armor": (worked_armor_condition, 3),
    "role_added_on_first_class": (role_added_on_first_class, 5),
    "role_first_on_first_class": (role_first_on_first_class, 3),
    "feature_above_level": (feature_above_level, 5),
    "advantage_line": (advantage_line, 5),
}


@pytest.mark.parametrize("case", sorted(CASES))
def test_the_copy_gives_the_delta_of_the_live_engine(hero, case):
    setup, expected = CASES[case]
    setup(hero)
    hero.refresh_from_db()
    assert move_one(hero) == expected
