"""Tests for the effect vocabulary, checks and plain-words text."""

import pytest
from django.core.exceptions import ValidationError

from character_build.tests import effect_factories
from character_options import effects, rules
from character_options.models import CharacterClass, Feat, FeatureOption, OptionFeature

STORY = "U625"


def one(**kw):
    base = {"id": "e1", "target": "max_hp", "amount": "fixed", "value": 2}
    return effects.normalize([{**base, **kw}])


def errors(items, **kw):
    return effects.effect_errors(items, source_kind=kw.pop("source_kind", "feat"), **kw)


def asi(**choose):
    block = {"count": 2, "from": [], "same_max": 2} | choose
    return one(target="ability", key="choice", choose=block, value=1, cap=20)


@pytest.mark.story(STORY)
def test_valid_effects_have_no_errors():
    assert errors(one()) == []
    assert errors(asi()) == []
    assert errors([]) == []


@pytest.mark.story(STORY)
def test_normalize_fills_ids_and_defaults():
    got = effects.normalize([{"id": "e2", "target": "ac"}, {"target": "max_hp"}, {"target": "ac"}])
    assert [e["id"] for e in got] == ["e2", "e1", "e3"]
    assert got[0]["condition"] == "always" and got[0]["cap"] is None and got[0]["value"] == 0
    assert effects.normalize("junk") == "junk"


@pytest.mark.story(STORY)
@pytest.mark.parametrize(
    ("change", "text"),
    [
        ({"target": "nope"}, "Unknown target"),
        ({"amount": "nope"}, "Unknown amount"),
        ({"condition": "nope"}, "Unknown condition"),
        ({"value": 0}, "not 0"),
        ({"value": 21}, "not 0"),
        ({"key": "strength"}, "no key"),
        ({"cap": 20}, "Only an ability"),
        ({"amount": "ability_mod", "value": 0}, "Choose an ability"),
        ({"amount": "proficient", "value": 0}, "skill or a saving"),
        ({"amount": "proficiency", "value": 3}, "no value"),
        ({"ability": "strength"}, "only for an ability modifier"),
        ({"junk": 1}, "Unknown fields"),
        ({"id": "BAD!"}, "id is"),
    ],
)
def test_effect_limits(change, text):
    messages = errors(one(**change))
    assert messages and all(m.startswith("Effect 1: ") for m in messages)
    assert any(text in m for m in messages)


@pytest.mark.story(STORY)
def test_list_limits():
    assert any("at most 8" in m for m in errors([one(id=f"a{n}")[0] for n in range(9)]))
    twice = one() + one()
    assert any("used twice" in m for m in errors(twice))
    assert errors("junk") == ["Effects must be a list."]
    assert errors(["junk"]) == ["Effect 1: Not a valid effect."]


@pytest.mark.story(STORY)
def test_expertise_is_for_skills_only():
    assert errors(one(target="skill", key="stealth", amount="expertise", value=0)) == []
    bad = one(target="save", key="wisdom", amount="expertise", value=0)
    assert any("only for a skill" in m for m in errors(bad))
    assert errors(one(target="save", key="wisdom", amount="proficient", value=0)) == []


@pytest.mark.story("U715")
def test_advantage_is_for_initiative_only():
    assert errors(one(target="initiative", amount="advantage", value=0)) == []
    for target in ({"target": "ac"}, {"target": "skill", "key": "stealth"}):
        bad = one(amount="advantage", value=0, **target)
        assert errors(bad) == ["Effect 1: Advantage is only for initiative."]
    five = one(target="initiative", amount="advantage", value=5)
    assert any("This amount has no value." in m for m in errors(five))


@pytest.mark.story("U715")
def test_describe_advantage():
    plain = one(target="initiative", amount="advantage", value=0)[0]
    assert effects.describe(plain) == "Advantage on Initiative rolls"
    bare = one(target="initiative", amount="advantage", value=0, condition="no_armor")[0]
    assert effects.describe(bare) == "Advantage on Initiative rolls while wearing no armor"


@pytest.mark.story(STORY)
@pytest.mark.parametrize(
    "choose",
    [
        {"count": 0},
        {"count": 7},
        {"same_max": 3},
        {"same_max": 0},
        {"from": ["nope"]},
        {"from": ["strength", "strength"]},
        {"from": ["strength"], "count": 3, "same_max": 2},
    ],
)
def test_choose_limits(choose):
    assert errors(asi(**choose))


@pytest.mark.story(STORY)
def test_choice_rule_by_source():
    assert errors(asi(), source_kind="option") == []
    assert errors(asi(), source_kind="feature", choice_kind="") == []
    assert any("choice" in m for m in errors(asi(), source_kind="feature", choice_kind="feat"))
    assert any("no choice" in m for m in errors(one(key="choice")))


@pytest.mark.story(STORY)
def test_choose_only_with_choice_key():
    items = one(target="ability", key="strength", choose={"count": 1})
    assert any("only for a player choice" in m for m in errors(items))


@pytest.mark.story(STORY)
def test_chosen_keys():
    effect = asi()[0]
    assert effects.chosen_keys(effect, {"e1": ["strength", "strength"]}) == ["strength"] * 2
    assert effects.chosen_keys(effect, {"e1": ["strength"]}) is None
    assert effects.chosen_keys(effect, {"e1": ["nope", "strength"]}) is None
    assert effects.chosen_keys(effect, {}) is None
    narrow = asi(same_max=1)[0]
    assert effects.chosen_keys(narrow, {"e1": ["strength", "strength"]}) is None
    assert [e["id"] for e in effects.choice_effects(one() + asi())] == ["e1"]


@pytest.mark.story(STORY)
def test_register_target_refuses_a_repeat():
    with pytest.raises(ValueError):
        effects.register_target("ac", "AC")
    effects.register_target("test_only", "Test", keys={"a"}, key_labels={"a": "Aye"})
    try:
        assert effects.TARGETS["test_only"].key_label("a") == "Aye"
    finally:
        del effects.TARGETS["test_only"]


@pytest.mark.story(STORY)
@pytest.mark.parametrize(
    ("change", "text"),
    [
        ({"amount": "per_level", "value": 2}, "Max HP +2 per level"),
        ({"target": "passive_perception", "value": 5}, "Passive Perception +5"),
        (
            {"target": "initiative", "amount": "proficiency", "value": 0},
            "Initiative + proficiency bonus",
        ),
        (
            {"target": "skill", "key": "stealth", "amount": "proficient", "value": 0},
            "Proficiency in Stealth",
        ),
        ({"target": "ac", "value": 1, "condition": "armor"}, "AC +1 while wearing armor"),
        ({"target": "ac", "value": -1}, "AC −1"),
    ],
)
def test_describe(change, text):
    assert effects.describe(one(**change)[0]) == text


@pytest.mark.story(STORY)
def test_describe_a_choice():
    assert effects.describe(asi()[0]) == "+1 to 2 abilities, at most +2 to one, max 20"


@pytest.mark.django_db
@pytest.mark.story(STORY)
def test_feat_clean_normalizes_and_checks(club):
    feat = Feat(club=club, name="X", effects=[{"target": "ac", "value": 1}])
    feat.full_clean()
    assert feat.effects[0]["id"] == "e1"
    feat.effects = [{"target": "nope"}]
    with pytest.raises(ValidationError) as caught:
        feat.full_clean()
    assert "effects" in caught.value.message_dict
    assert effect_factories.tough(club).effects[0]["id"] == "e1"


@pytest.mark.django_db
@pytest.mark.story(STORY)
def test_option_and_feature_clean_check_effects(club):
    cls = CharacterClass.objects.create(club=club, name="Fighter")
    feature = OptionFeature(club=club, character_class=cls, name="Style", choice_kind="option")
    feature.choice_count = 1
    feature.effects = asi()
    with pytest.raises(ValidationError) as caught:
        feature.full_clean()
    assert "effects" in caught.value.message_dict
    feature.effects = one(target="ac", value=1)
    feature.full_clean()
    feature.save()
    option = FeatureOption(feature=feature, name="Defense", effects=[{"target": "nope"}])
    with pytest.raises(ValidationError):
        option.full_clean()
    option.effects = [{"target": "ac", "value": 1, "condition": "armor"}]
    option.full_clean()
    assert option.effects[0]["id"] == "e1"


@pytest.mark.story(STORY)
def test_validate_feature_reports_effects():
    fields = {"name": "X", "level": 1, "effects": [{"target": "nope"}]}
    assert "effects" in rules.feature_field_errors(fields)
    assert "effects" not in rules.feature_field_errors({**fields, "effects": []})
