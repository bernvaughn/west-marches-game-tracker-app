"""Tests for sheet numbers: bases, the counting rule, conditions, caps and adjustments."""

import pytest

from character_build import build, numbers
from character_build.models import CharacterChoice, NumberAdjustment
from character_build.tests import effect_factories as factories
from character_options.effects import normalize
from character_options.models import CharacterClass, Feat, OptionFeature

SWITCH = "U626"
EFFECTS = "U625"
WORKING = "U627"
ADJUST = "U628"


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
    character.level = 3
    character.strength = 18
    character.dexterity = 14
    character.max_hp = 20
    character.armor_class = 15
    character.wisdom = 16
    character.save()
    character.slot_feature = slot
    character.fighter = fighter
    return character


def pick(hero, feat, *, pre=False, parts=None, slot=0):
    return CharacterChoice.objects.create(
        character=hero,
        feature=hero.slot_feature,
        slot=slot,
        feat=feat,
        pre_automation=pre,
        parts=parts or {},
    )


def number(hero, target, key=""):
    return numbers.sheet_number(hero, target, key)


def grant(club, hero, effects, **kw):
    return OptionFeature.objects.create(
        club=club,
        character_class=hero.fighter,
        name=kw.pop("name", "Granted"),
        level=1,
        effects=normalize(effects),
        **kw,
    )


@pytest.mark.django_db
@pytest.mark.story(EFFECTS)
def test_a_pick_after_the_switch_adds_to_a_hand_number(club, hero):
    pick(hero, factories.tough(club))
    got = number(hero, "max_hp")
    assert got.base_kind == "hand"
    assert got.base.amount == 20 and got.base.label == "Entered by hand"
    assert got.total == 26
    line = got.effects[0]
    assert (line.label, line.amount, line.counted) == ("Tough", 6, True)
    assert line.detail == "Max HP +2 per level"


@pytest.mark.django_db
@pytest.mark.story(SWITCH)
def test_a_pick_before_the_switch_adds_nothing_to_a_hand_number(club, hero):
    pick(hero, factories.tough(club), pre=True)
    got = number(hero, "max_hp")
    assert got.total == 20
    line = got.effects[0]
    assert line.amount is None and not line.counted
    assert line.detail == "In the hand-entered number"


@pytest.mark.django_db
@pytest.mark.story(SWITCH)
def test_a_granted_feature_adds_nothing_to_a_hand_number(club, hero):
    grant(club, hero, [{"target": "ac", "amount": "fixed", "value": 1}])
    got = number(hero, "ac")
    assert got.total == 15
    assert got.effects[0].detail == "In the hand-entered number"


@pytest.mark.django_db
@pytest.mark.story(EFFECTS)
def test_passive_perception_and_initiative(club, hero):
    pick(hero, factories.observant(club), slot=0)
    assert number(hero, "passive_perception").base.amount == 13
    assert number(hero, "passive_perception").base.label == "10 + Perception"
    assert number(hero, "passive_perception").total == 18
    CharacterChoice.objects.all().delete()
    pick(hero, factories.alert_2014(club), pre=True)
    got = number(hero, "initiative")
    assert got.base_kind == "computed"
    assert got.base.amount == 2
    assert got.total == 7


@pytest.mark.django_db
@pytest.mark.story(EFFECTS)
def test_skills_and_saves_count_every_effect(club, hero):
    grant(
        club,
        hero,
        [
            {"target": "skill", "key": "stealth", "amount": "proficient"},
            {"target": "skill", "key": "stealth", "amount": "fixed", "value": 1},
            {"target": "save", "key": "dexterity", "amount": "proficiency"},
        ],
    )
    stealth = number(hero, "skill", "stealth")
    assert stealth.base.amount == 4
    assert stealth.total == 5
    assert number(hero, "save", "dexterity").total == 2 + 2
    row = next(r for r in build.skill_rows(hero) if r.key == "stealth")
    assert row.modifier == 5 and row.modifier_text == "+5" and row.proficient


@pytest.mark.django_db
@pytest.mark.story(EFFECTS)
def test_amounts(club, hero):
    grant(
        club,
        hero,
        [
            {"target": "initiative", "amount": "per_class_level", "value": 1},
            {"target": "initiative", "amount": "ability_mod", "ability": "strength"},
            {"target": "initiative", "amount": "proficiency"},
        ],
    )
    got = number(hero, "initiative")
    assert [line.amount for line in got.effects] == [3, 4, 2]
    assert got.total == 2 + 3 + 4 + 2


@pytest.mark.django_db
@pytest.mark.story(EFFECTS)
def test_a_blank_ability_makes_the_total_a_dash(club, hero):
    hero.dexterity = None
    hero.save()
    grant(club, hero, [{"target": "initiative", "amount": "fixed", "value": 2}])
    got = number(hero, "initiative")
    assert got.total is None and got.base.amount is None
    assert got.effects[0].amount == 2
    assert number(hero, "skill", "stealth").total is None
    row = next(r for r in build.skill_rows(hero) if r.key == "stealth")
    assert row.modifier_text == "—"


@pytest.mark.django_db
@pytest.mark.story(WORKING)
def test_a_blank_hand_base_gives_no_total_but_shows_lines(club, hero):
    hero.max_hp = None
    hero.save()
    pick(hero, factories.tough(club))
    got = number(hero, "max_hp")
    assert got.total is None and got.base.amount is None
    assert got.effects[0].amount == 6


@pytest.mark.django_db
@pytest.mark.story(EFFECTS)
def test_a_condition_shows_and_adds_nothing(club, hero):
    pick(hero, _feat(club, "Defense", [{"target": "ac", "value": 1, "condition": "armor"}]))
    got = number(hero, "ac")
    assert got.total == 15
    line = got.effects[0]
    assert (line.detail, line.counted, line.amount) == (numbers.NEEDS_WORKED_AC, False, 1)


def _feat(club, name, effects):
    return Feat.objects.create(club=club, name=name, effects=normalize(effects))


@pytest.mark.django_db
@pytest.mark.story(EFFECTS)
def test_asi_adds_and_caps_an_ability(club, hero):
    feat = factories.asi_feat(club)
    pick(hero, feat, parts={"e1": ["strength", "dexterity"]})
    assert number(hero, "ability", "strength").total == 19
    assert number(hero, "ability", "dexterity").total == 15
    assert numbers.ability_scores(hero)["strength"] == 19
    # The modifier follows the worked score.
    assert number(hero, "initiative").base.amount == 2


@pytest.mark.django_db
@pytest.mark.story(EFFECTS)
def test_a_capped_line_adds_only_up_to_the_cap(club, hero):
    hero.strength = 19
    hero.save()
    pick(hero, factories.asi_feat(club), parts={"e1": ["strength", "strength"]})
    got = number(hero, "ability", "strength")
    assert got.total == 20
    line = got.effects[0]
    assert line.amount == 1 and "capped at 20" in line.detail


@pytest.mark.django_db
@pytest.mark.story(ADJUST)
def test_an_adjustment_comes_last_and_may_pass_a_cap(club, hero):
    hero.strength = 19
    hero.save()
    pick(hero, factories.asi_feat(club), parts={"e1": ["strength", "strength"]})
    NumberAdjustment.objects.create(
        character=hero, target="ability", key="strength", amount=2, note="Belt"
    )
    got = number(hero, "ability", "strength")
    assert got.total == 22
    assert (got.adjustment.label, got.adjustment.amount, got.adjustment.detail) == (
        "Adjustment",
        2,
        "Belt",
    )


@pytest.mark.django_db
@pytest.mark.story(ADJUST)
def test_an_adjustment_on_a_blank_base_keeps_the_dash(hero):
    hero.max_hp = None
    hero.save()
    NumberAdjustment.objects.create(character=hero, target="max_hp", amount=3, note="x")
    got = number(hero, "max_hp")
    assert got.total is None and got.adjustment.amount == 3


@pytest.mark.django_db
@pytest.mark.story(WORKING)
def test_every_number_is_listed(hero):
    got = numbers.sheet_numbers(hero)
    assert len(got) == 6 + 4 + 18 + 6 + 1
    assert ("passive_perception", "") in got and ("save", "wisdom") in got


@pytest.mark.django_db
@pytest.mark.story(WORKING)
def test_register_base_replaces_a_base(hero):
    original = numbers._BASES["ac"]
    try:
        numbers.register_base("ac", lambda ctx, key: (10, "Armor"), kind="computed")
        got = number(hero, "ac")
        assert (got.base.label, got.total, got.base_kind) == ("Armor", 10, "computed")
        with pytest.raises(ValueError):
            numbers.register_base("nope", lambda ctx, key: (1, "x"), kind="hand")
    finally:
        numbers._BASES["ac"] = original


def skill_proficiency(club, hero):
    grant(club, hero, [{"target": "skill", "key": "perception", "amount": "proficient"}])


@pytest.mark.django_db
@pytest.mark.story("U713")
def test_passive_perception_is_ten_plus_the_worked_skill(club, hero):
    hero.wisdom = 14
    hero.save()
    skill_proficiency(club, hero)
    pick(hero, factories.observant(club))
    got = number(hero, "passive_perception")
    assert got.base_kind == "computed"
    assert got.base.label == "10 + Perception"
    assert got.base.amount == 14
    assert got.total == 19


@pytest.mark.django_db
@pytest.mark.story("U713")
def test_passive_perception_follows_the_skill_adjustment(club, hero):
    NumberAdjustment.objects.create(character=hero, target="skill", key="perception", amount=2)
    NumberAdjustment.objects.create(character=hero, target="passive_perception", amount=1)
    assert number(hero, "passive_perception").total == 10 + 3 + 2 + 1


@pytest.mark.django_db
@pytest.mark.story("U713")
def test_blank_wisdom_gives_a_blank_passive_perception(club, hero):
    hero.wisdom = None
    hero.save()
    pick(hero, factories.observant(club))
    got = number(hero, "passive_perception")
    assert got.base.amount is None
    assert got.total is None


@pytest.mark.django_db
@pytest.mark.story("U713")
def test_an_older_pick_counts_on_the_computed_base(club, hero):
    pick(hero, factories.observant(club), pre=True)
    assert number(hero, "passive_perception").total == 18


@pytest.mark.django_db
@pytest.mark.story("U715")
def test_advantage_shows_a_line_and_adds_no_number(club, hero):
    before = number(hero, "initiative").total
    grant(club, hero, [{"target": "initiative", "amount": "advantage"}])
    got = number(hero, "initiative")
    assert got.total == before
    assert got.advantage is True
    line = got.effects[0]
    assert (line.advantage, line.amount, line.counted) == (True, None, True)
    assert line.detail == "Advantage on Initiative rolls"


@pytest.mark.django_db
@pytest.mark.story("U715")
def test_advantage_with_an_unmet_condition_gives_none(club, hero):
    grant(club, hero, [{"target": "initiative", "amount": "advantage", "condition": "no_armor"}])
    got = number(hero, "initiative")
    assert got.advantage is False
    assert got.effects[0].detail == numbers.NEEDS_WORKED_AC
    assert got.effects[0].counted is False


@pytest.mark.django_db
@pytest.mark.story("U714")
def test_hand_rule_total_matches_the_old_rule(club, hero):
    assert numbers.hand_rule_total(hero, "passive_perception", 13) == 13
    feat = factories.observant(club)
    pick(hero, feat)
    assert numbers.hand_rule_total(hero, "passive_perception", 13) == 18
    CharacterChoice.objects.all().delete()
    pick(hero, feat, pre=True)
    assert numbers.hand_rule_total(hero, "passive_perception", 13) == 13
