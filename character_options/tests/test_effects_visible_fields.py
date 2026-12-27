"""The effect editor and the save path use the same fields."""

import json
from itertools import product

import pytest

from character_options import effects as rules
from character_options.forms_effects import EffectFormSet
from character_options.models import Feat
from character_options.rules import ABILITY_KEYS
from character_options.tests.test_effects_admin import feat_data, feat_url, rows

pytestmark = pytest.mark.story("U1768")

TRAINING = {"target": "armor_training", "key": "light"}


@pytest.mark.django_db
@pytest.mark.parametrize("stale", [{"value": ""}, {"value": "3", "condition": "armor"}])
def test_feat_editor_saves_training_with_default_amount(club, club_admin, login, stale):
    response = login(club_admin).post(
        feat_url("create", club), feat_data({**TRAINING, "amount": "fixed", **stale})
    )
    assert response.status_code == 302
    (effect,) = Feat.objects.get().effects
    assert effect["amount"] == "proficient"
    assert effect["value"] == 0
    assert effect["condition"] == "always"
    assert rules.describe(effect) == "Training with Light armor"


def test_skill_drops_stale_choice_and_cap():
    row = dict(
        target="skill",
        key="athletics",
        value="1",
        cap="20",
        choose_count="1",
        choose_from=["athletics"],
        same_max="1",
        with_save="on",
        ability=min(ABILITY_KEYS),
    )
    formset = EffectFormSet(rows(row), effects=[], prefix="effects")
    (effect,) = formset.collect(source_kind="feat")
    assert effect["cap"] is None
    assert effect["ability"] == ""
    assert "choose" not in effect
    assert "with_save" not in effect


def test_summaries_and_editor_rules():
    saved = {**TRAINING, "id": "e1", "amount": "proficient"}
    formset = EffectFormSet(effects=[saved], prefix="effects")
    assert json.loads(formset.field_rules_json) == rules.field_rules()
    assert formset.forms[0].effect_summary == "Training with Light armor"
    assert formset.forms[1].effect_summary == ""
    posted = EffectFormSet(rows(saved, initial=1), effects=[saved], prefix="effects")
    assert posted.forms[0].effect_summary == ""
    assert posted.as_unbound().forms[0].effect_summary == "Training with Light armor"


@pytest.mark.parametrize("value, summary", [("3", "Max HP +3"), ("bad", "")])
def test_summary_cleans_posted_strings(value, summary):
    row = {"id": "e1", "target": "max_hp", "value": value}
    posted = EffectFormSet(rows(row, initial=1), effects=[row], prefix="effects")
    assert posted.as_unbound().forms[0].effect_summary == summary


def test_choice_without_count_has_no_summary():
    row = {"id": "e1", "target": "ability", "key": "choice", "value": "1"}
    posted = EffectFormSet(rows(row, initial=1), effects=[row], prefix="effects")
    assert posted.as_unbound().forms[0].effect_summary == ""


def test_special_keys_and_unknown_targets():
    for target in ("", "unknown"):
        assert rules.visible_fields(target, "", "fixed") == {"target"}
    assert rules.amounts_for("skill", "all") == ("proficient", "half_proficiency")
    assert rules.conditions_for("skill", "all") == ("always",)
    assert rules.visible_fields("skill", "all", "proficient") == {"target", "key", "amount"}
    assert rules.visible_fields("ability", "choice", "fixed") == {
        "target",
        "key",
        "choose",
        "cap",
        "amount",
        "value",
        "condition",
        "with_save",
    }
    assert rules.field_rules()["overrides"] == {
        "skill|all": {"amounts": ["proficient", "half_proficiency"], "conditions": ["always"]}
    }


@pytest.mark.parametrize("target", rules.TARGETS)
def test_fields_for_each_amount(target):
    spec = rules.TARGETS[target]
    key = min(spec.keys, default="")
    amounts = rules.amounts_for(target, key)
    conditions = rules.conditions_for(target, key)
    assert rules.field_rules()["targets"][target] == {
        "keys": bool(spec.keys),
        "cap": spec.cap,
        "amounts": list(amounts),
        "conditions": list(conditions),
    }
    for amount in amounts:
        expected = {"target"}
        if spec.keys:
            expected.add("key")
        if spec.cap:
            expected.add("cap")
        if len(amounts) > 1:
            expected.add("amount")
        if conditions != ("always",):
            expected.add("condition")
        if amount in rules.VALUE_AMOUNTS or amount in (
            "flat_base",
            "base_ability",
            "proficiency_times",
        ):
            expected.add("value")
        if amount in ("ability_mod", "base_ability"):
            expected.add("ability")
        assert rules.visible_fields(target, key, amount) == expected


@pytest.mark.parametrize("target", rules.TARGETS)
def test_editor_options_match_validator(target):
    # Some amounts need a particular condition, such as advantage on a save.
    key = min(rules.TARGETS[target].keys, default="")
    amounts = set()
    conditions = set()
    for amount, condition in product(rules.AMOUNT_KEYS, rules.CONDITION_KEYS):
        for ability, value in product(("", min(ABILITY_KEYS)), (0, 1, 3)):
            effect = dict(
                id="e1",
                target=target,
                key=key,
                amount=amount,
                condition=condition,
                ability=ability,
                value=value,
            )
            if not rules.effect_errors([effect], source_kind="feature", state_name="x"):
                amounts.add(amount)
                conditions.add(condition)
                break
    assert amounts == set(rules.amounts_for(target, key))
    assert conditions == set(rules.conditions_for(target, key))
