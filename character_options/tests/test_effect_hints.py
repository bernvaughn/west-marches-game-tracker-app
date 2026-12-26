import pytest

from character_options import effects as effect_rules
from character_options.effect_hints import find_hints
from character_options.models import Feat, FeatureOption, OptionFeature


def hints(text, effects=(), **kwargs):
    return find_hints(text, list(effects), source_kind="feat", **kwargs)


def only(text):
    found = hints(text)
    assert len(found) == 1
    assert not effect_rules.effect_errors([found[0].effect], source_kind="feat")
    return found[0]


@pytest.mark.story("U1645")
def test_ac_base_ability_mod():
    hint = only("Your base AC is 10 + your Dexterity modifier + your Charisma modifier.")
    assert hint.key == "ac_base"
    assert hint.effect["amount"] == "ability_mod"
    assert hint.effect["ability"] == "charisma"
    assert hint.effect["condition"] == "no_armor"


@pytest.mark.story("U1645")
def test_ac_base_fixed_flat_and_base_ability():
    fixed = only("While you wear no armor, your AC equals 13 + your Dexterity modifier.")
    assert (fixed.effect["amount"], fixed.effect["value"]) == ("fixed", 3)
    base = only("Your base AC is 12 plus your Constitution modifier.")
    assert (base.effect["amount"], base.effect["value"]) == ("base_ability", 12)
    assert base.effect["ability"] == "constitution"
    flat = only("Your base AC is 13.")
    assert (flat.effect["amount"], flat.effect["value"]) == ("flat_base", 13)


@pytest.mark.story("U1645")
def test_ac_condition():
    light = only("In light armor or none, your base AC is 12 + your Constitution modifier.")
    assert light.effect["condition"] == "light_or_no_armor_no_shield"
    shield = only("With no shield, your base AC is 13.")
    assert shield.effect["condition"] == "no_armor_no_shield"


@pytest.mark.story("U1646")
def test_other_patterns():
    ac = only("You gain a +1 bonus to AC while wearing armor.")
    assert (ac.key, ac.effect["condition"], ac.effect["value"]) == ("ac", "armor", 1)
    assert only("You gain a +2 bonus to Armor Class.").effect["condition"] == "always"
    found = hints("You have resistance to fire and cold damage.")
    assert [h.key for h in found] == ["resistance:fire", "resistance:cold"]
    assert only("Your walking speed increases by 10 feet.").effect["value"] == 10
    assert only("You have advantage on initiative rolls.").effect["amount"] == "advantage"
    assert only("Your Hit Point maximum increases by 2.").effect["amount"] == "fixed"
    per_level = only("Your Hit Point maximum increases by 1 whenever you gain a level.")
    assert per_level.effect["amount"] == "per_level"


@pytest.mark.story("U1647")
@pytest.mark.parametrize(
    "text",
    [
        "While raging, you have resistance to fire damage.",
        "For 1 minute, your speed increases by 10 feet.",
        "In Wild Shape, your base AC is 13.",
        "As a reaction, you gain resistance to cold damage.",
        "Until the end of your turn, you have advantage on initiative.",
        "While you are in beast form, your speed increases by 10 feet.",
    ],
)
def test_situational_sentence_skipped(text):
    assert hints(text) == []


@pytest.mark.story("U1647")
def test_perform_is_not_a_form():
    assert len(hints("When you perform a rite, your speed increases by 10 feet.")) == 1


@pytest.mark.story("U1648")
def test_covered_or_dismissed():
    text = "You have resistance to fire and cold damage. Your speed increases by 10 feet."
    covered = [{"target": "resistance", "key": "fire"}, {"target": "speed"}]
    assert [h.key for h in hints(text, covered)] == ["resistance:cold"]
    assert hints(text, dismissed=["resistance:fire", "resistance:cold", "speed"]) == []


@pytest.mark.story("U1649")
@pytest.mark.parametrize("model", [Feat, OptionFeature, FeatureOption])
def test_field_has_db_default(model):
    field = model._meta.get_field("effect_hints_dismissed")
    assert field.db_default == []
