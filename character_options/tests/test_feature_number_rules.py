"""Tests for the uses, recharge and level table rules on a feature."""

import copy

import pytest
from django.core.exceptions import ValidationError

from character_options import rules
from character_options.models import CharacterClass, OptionFeature

BASE = {"name": "Rage", "level": 1}
TABLE = {
    "columns": ["Energy dice", "Die"],
    "rows": [
        {"level": 3, "values": ["4d6", "d6"]},
        {"level": 5, "values": ["6d8", "d8"]},
    ],
}


def errors(**extra):
    return rules.feature_field_errors({**BASE, **extra})


def with_table(**change):
    table = copy.deepcopy(TABLE)
    table.update(change)
    return errors(level_table=table)


@pytest.mark.story("U451")
def test_blank_fields_are_valid():
    assert errors() == {}
    assert errors(uses_kind="", uses_count=0, uses_ability="", recharge="", level_table={}) == {}
    assert errors(level_table=None) == {}


@pytest.mark.story("U451")
@pytest.mark.parametrize(
    "fields",
    [
        {"uses_kind": "fixed", "uses_count": 3},
        {"uses_kind": "fixed", "uses_count": 20},
        {"uses_kind": "proficiency"},
        {"uses_kind": "ability", "uses_ability": "wisdom"},
        {"recharge": "long"},
        pytest.param({"recharge": "short_one"}, marks=pytest.mark.story("U797")),
        {"uses_kind": "fixed", "uses_count": 1, "recharge": "dawn"},
    ],
)
def test_good_uses_and_recharge(fields):
    assert errors(**fields) == {}


@pytest.mark.story("U451")
@pytest.mark.parametrize(
    ("fields", "key"),
    [
        ({"uses_kind": "magic"}, "uses_kind"),
        ({"uses_kind": "fixed", "uses_count": 0}, "uses_count"),
        ({"uses_kind": "fixed", "uses_count": 21}, "uses_count"),
        ({"uses_kind": "fixed", "uses_count": True}, "uses_count"),
        ({"uses_kind": "fixed", "uses_count": "3"}, "uses_count"),
        ({"uses_kind": "fixed", "uses_count": 2, "uses_ability": "wisdom"}, "uses_ability"),
        ({"uses_kind": "", "uses_count": 2}, "uses_count"),
        ({"uses_kind": "proficiency", "uses_count": 2}, "uses_count"),
        ({"uses_kind": "proficiency", "uses_ability": "wisdom"}, "uses_ability"),
        ({"uses_kind": "ability"}, "uses_ability"),
        ({"uses_kind": "ability", "uses_ability": "luck"}, "uses_ability"),
        ({"uses_kind": "ability", "uses_ability": "wisdom", "uses_count": 1}, "uses_count"),
        ({"recharge": "weekly"}, "recharge"),
    ],
)
def test_bad_uses_and_recharge(fields, key):
    assert key in errors(**fields)


@pytest.mark.story("U452")
def test_good_table():
    assert errors(level_table=TABLE) == {}


@pytest.mark.story("U452")
@pytest.mark.parametrize(
    "table",
    [
        "text",
        [],
        {"columns": ["A"]},
        {**TABLE, "extra": 1},
        {"columns": [], "rows": TABLE["rows"]},
        {"columns": [f"C{i}" for i in range(13)], "rows": [{"level": 1, "values": [""] * 13}]},
        {"columns": ["x" * 31], "rows": [{"level": 1, "values": ["a"]}]},
        {"columns": [" "], "rows": [{"level": 1, "values": ["a"]}]},
        {"columns": ["A", "a"], "rows": [{"level": 1, "values": ["a", "b"]}]},
        {"columns": ["A"], "rows": []},
        {"columns": ["A"], "rows": [{"level": n, "values": ["a"]} for n in range(1, 22)]},
        {"columns": ["A"], "rows": [{"level": 5, "values": ["a"]}, {"level": 3, "values": ["b"]}]},
        {"columns": ["A"], "rows": [{"level": 3, "values": ["a"]}, {"level": 3, "values": ["b"]}]},
        {"columns": ["A"], "rows": [{"level": 0, "values": ["a"]}]},
        {"columns": ["A"], "rows": [{"level": 21, "values": ["a"]}]},
        {"columns": ["A"], "rows": [{"level": True, "values": ["a"]}]},
        {"columns": ["A", "B"], "rows": [{"level": 1, "values": ["a"]}]},
        {"columns": ["A"], "rows": [{"level": 1, "values": ["x" * 21]}]},
        {"columns": ["A"], "rows": [{"level": 1, "values": [1]}]},
        {"columns": ["A"], "rows": [{"level": 1, "values": ["a"], "note": "x"}]},
    ],
)
def test_bad_table(table):
    assert "level_table" in errors(level_table=table)


@pytest.mark.story("U452")
def test_table_limits_are_accepted_at_the_edge():
    table = {
        "columns": ["x" * 30] + [f"C{i}" for i in range(11)],
        "rows": [{"level": n, "values": ["y" * 20] + [""] * 11} for n in range(1, 21)],
    }
    assert errors(level_table=table) == {}


@pytest.mark.story("U451")
def test_every_error_comes_back_together():
    result = errors(
        choice_kind="skill",
        choice_count=0,
        uses_kind="fixed",
        uses_count=0,
        recharge="weekly",
        level_table="bad",
    )
    assert {"choice_count", "uses_count", "recharge", "level_table"} <= set(result)
    assert "choice_kind" not in result
    result = errors(choice_kind="nope", uses_kind="magic")
    assert {"choice_kind", "uses_kind"} <= set(result)


@pytest.mark.django_db
@pytest.mark.story("U451")
def test_model_clean_rejects_bad_numbers(club):
    fighter = CharacterClass.objects.create(club=club, name="Fighter")
    good = OptionFeature(club=club, character_class=fighter, name="Rage", level_table=TABLE)
    good.full_clean()
    bad = OptionFeature(club=club, character_class=fighter, name="Rage", uses_kind="fixed")
    with pytest.raises(ValidationError) as caught:
        bad.full_clean()
    assert "uses_count" in caught.value.message_dict


@pytest.mark.story("U793")
@pytest.mark.parametrize(
    "cost",
    [
        None,
        [],
        {"kind": []},
        {"kind": ""},
        {"kind": "resource"},
        {"kind": "spell_slot"},
        {"kind": "spell_slot", "min_level": 0},
        {"kind": "spell_slot", "min_level": 10},
        {"kind": "spell_slot", "min_level": True},
        {"kind": "spell_slot", "min_level": 2.0},
        {"kind": "spell_slot", "min_level": "2"},
        {"kind": "spell_slot", "min_level": 2, "amount": 1},
        {"kind": "pact_slot", "min_level": 2},
    ],
)
def test_reject_bad_restore_cost(cost):
    assert "restore_with" in errors(uses_kind="fixed", uses_count=1, restore_with=cost)


@pytest.mark.story("U793")
@pytest.mark.parametrize(
    "cost",
    [
        {"kind": "spell_slot", "min_level": 1},
        {"kind": "spell_slot", "min_level": 9},
        {"kind": "pact_slot"},
    ],
)
def test_restore_cost_requires_uses(cost):
    assert "restore_with" in errors(restore_with=cost)
    assert not errors(uses_kind="fixed", uses_count=1, restore_with=cost)
    assert not errors(restore_with={})


POOL_TABLE = {
    "columns": ["Uses"],
    "rows": [{"level": 1, "values": ["2"]}, {"level": 5, "values": ["Unlimited"]}],
}


def pool_table(*firsts):
    return {
        "columns": ["Uses"],
        "rows": [{"level": i + 1, "values": [v]} for i, v in enumerate(firsts)],
    }


@pytest.mark.story("U795")
def test_table_uses_need_a_table():
    assert "uses_kind" in errors(uses_kind="table")
    assert errors(uses_kind="table", level_table=POOL_TABLE) == {}


@pytest.mark.story("U795")
@pytest.mark.parametrize("bad", ["31", "d6", "", "٣", "-1"])
def test_table_uses_refuse_bad_first_column(bad):
    assert "uses_kind" in errors(uses_kind="table", level_table=pool_table("2", bad))


@pytest.mark.story("U795")
@pytest.mark.parametrize("good", ["0", "30", "Unlimited", "UNLIMITED"])
def test_table_uses_accept_good_first_column(good):
    assert errors(uses_kind="table", level_table=pool_table("2", good)) == {}


@pytest.mark.story("U795")
def test_pool_must_be_known_and_have_uses():
    assert errors(uses_kind="fixed", uses_count=1, resource="rage") == {}
    assert errors(uses_kind="fixed", uses_count=1, resource="nope") == {"resource": "Unknown pool."}
    assert errors(resource="rage") == {"resource": "A pool needs uses."}


@pytest.mark.story("U796")
@pytest.mark.parametrize("amount", [1, 5, 30])
def test_resource_restore_cost_requires_uses(amount):
    cost = {"kind": "resource", "resource": "sorcery_points", "amount": amount}
    assert not errors(uses_kind="fixed", uses_count=1, restore_with=cost)
    assert errors(restore_with=cost)["restore_with"] == "A restore cost needs uses."
    own_pool = errors(uses_kind="fixed", uses_count=1, resource="sorcery_points", restore_with=cost)
    assert own_pool["restore_with"] == "A pool cannot pay for its own uses."


@pytest.mark.story("U796")
@pytest.mark.parametrize(
    "overrides",
    [
        {"resource": "unknown"},
        {"resource": []},
        {"amount": 0},
        {"amount": 31},
        {"amount": True},
        {"amount": 5.0},
        {"min_level": 2},
    ],
)
def test_reject_bad_resource_restore_cost(overrides):
    cost = {"kind": "resource", "resource": "sorcery_points", "amount": 5} | overrides
    assert "restore_with" in errors(uses_kind="fixed", uses_count=1, restore_with=cost)
