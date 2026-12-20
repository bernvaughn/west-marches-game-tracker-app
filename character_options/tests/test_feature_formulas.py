"""Tests for feature formulas: rules, maths, model clean and the GM form."""

import pytest
from django.core.exceptions import ValidationError

from character_options import feature_numbers as fn
from character_options import rules
from character_options.models import CharacterClass, OptionFeature
from character_options.tests.test_feature_numbers_form import post_data, url

pytestmark = pytest.mark.story("U773")

TEMP = {"name": "Temp HP", "per_level": 3}
CR = {"name": "Max CR", "per_level": 1, "divisor": 3}
WARD = {"name": "Ward HP", "per_level": 2, "ability": "intelligence"}
YOU = {"name": "Temp HP (you)", "per_level": 1, "ability": "charisma"}
OTHERS = {"name": "Temp HP (others)", "per_level": 1, "divisor": 2, "ability": "charisma"}


def errors(formulas, **extra):
    fields = {"name": "Circle Forms", "level": 3, "formulas": formulas, **extra}
    return rules.feature_field_errors(fields)


def test_examples_are_valid_and_key_is_optional():
    assert errors([TEMP, CR]) == {}
    assert errors([WARD]) == {}
    assert errors([YOU, OTHERS]) == {}
    assert errors([]) == {}
    assert rules.feature_field_errors({"name": "X", "level": 1}) == {}


@pytest.mark.parametrize(
    "formulas",
    [
        [{"name": f"F{i}", "per_level": 1} for i in range(5)],
        [{"name": "", "per_level": 1}],
        [{"name": "x" * 31, "per_level": 1}],
        [{"name": 4, "per_level": 1}],
        [TEMP, {"name": "temp hp", "per_level": 1}],
        [{"name": "Die", "per_level": 1}],
        [{"name": "A", "per_level": 11}],
        [{"name": "A", "per_level": -1, "ability": "wisdom"}],
        [{"name": "A", "per_level": True}],
        [{"name": "A", "per_level": 1, "divisor": 0}],
        [{"name": "A", "per_level": 1, "divisor": 11}],
        [{"name": "A", "per_level": 1, "extra": 1}],
        [{"name": "A", "per_level": 1, "ability": "luck"}],
        [{"name": "A", "per_level": 0}],
        ["Temp HP"],
        "Temp HP",
    ],
)
def test_bad_formulas_are_refused(formulas):
    table = {"columns": ["Die"], "rows": [{"level": 1, "values": ["d6"]}]}
    assert "formulas" in errors(formulas, level_table=table)


def test_zero_per_level_with_ability_is_valid():
    assert errors([{"name": "Bonus", "per_level": 0, "ability": "wisdom"}]) == {}


def test_normalize_fills_defaults_and_strips():
    assert rules.normalize_formulas([{"name": " Temp HP ", "per_level": 3}]) == [
        {"name": "Temp HP", "per_level": 3, "divisor": 1, "ability": ""}
    ]
    assert rules.normalize_formulas("x") == "x"


def test_formula_values():
    assert fn.formula_value(TEMP, 7, None) == 21
    assert fn.formula_value(CR, 7, None) == 2
    assert fn.formula_value(WARD, 5, {"intelligence": 16}) == 13
    assert fn.formula_value(YOU, 10, {"charisma": 18}) == 14
    assert fn.formula_value(OTHERS, 10, {"charisma": 18}) == 9


def test_formula_never_below_zero_and_blank_score_is_none():
    assert fn.formula_value(WARD, 1, {"intelligence": 1}) == 0
    assert fn.formula_value(WARD, 5, {"intelligence": None}) is None
    assert fn.formula_value(WARD, 5, None) is None


def test_summaries():
    assert fn.formula_summary(TEMP) == "3 × level"
    assert fn.formula_summary(CR) == "level ÷ 3 (round down)"
    assert fn.formula_summary(WARD) == "2 × level + Intelligence modifier"
    assert fn.formula_summary(OTHERS) == "level ÷ 2 (round down) + Charisma modifier"
    assert fn.formula_summary({"name": "B", "per_level": 0, "ability": "wisdom"}) == (
        "Wisdom modifier"
    )
    assert fn.formulas_summary([TEMP, CR]) == "Temp HP: 3 × level; Max CR: level ÷ 3 (round down)"
    assert fn.formulas_summary([]) == ""


def test_formula_values_pairs():
    assert fn.formula_values([TEMP, CR], 7, None) == [("Temp HP", "21"), ("Max CR", "2")]
    assert fn.formula_values([WARD], 5, {}) == [("Ward HP", "2 × level + Intelligence modifier")]


@pytest.fixture
def druid(club):
    return CharacterClass.objects.create(club=club, name="Druid")


@pytest.mark.django_db
def test_model_clean_normalizes_and_refuses(club, druid):
    feature = OptionFeature(
        club=club, character_class=druid, name="Circle Forms", level=3, formulas=[TEMP]
    )
    feature.full_clean()
    assert feature.formulas == [{**TEMP, "divisor": 1, "ability": ""}]
    feature.formulas = [TEMP, TEMP]
    with pytest.raises(ValidationError) as exc:
        feature.full_clean()
    assert "formulas" in exc.value.message_dict


@pytest.mark.django_db
def test_new_feature_defaults_to_no_formulas(club, druid):
    feature = OptionFeature.objects.create(club=club, character_class=druid, name="Rage", level=1)
    assert feature.formulas == []


@pytest.mark.django_db
def test_gm_edit_keeps_formulas(club, club_admin, login, druid):
    feature = OptionFeature.objects.create(
        club=club, character_class=druid, name="Circle Forms", level=3, formulas=[TEMP]
    )
    c = login(club_admin)
    edit = url("edit", club, "classes", druid, feature.pk)
    response = c.post(edit, post_data(name="Circle Forms", level="3"))
    assert response.status_code == 302
    feature.refresh_from_db()
    assert feature.formulas == [TEMP]


@pytest.mark.django_db
def test_gm_edit_refused_when_table_column_clashes_with_formula(club, club_admin, login, druid):
    feature = OptionFeature.objects.create(
        club=club, character_class=druid, name="Circle Forms", level=3, formulas=[TEMP]
    )
    c = login(club_admin)
    edit = url("edit", club, "classes", druid, feature.pk)
    response = c.post(
        edit,
        post_data(name="Circle Forms", level="3", level_table="Level | Temp HP\n3 | 9"),
    )
    assert response.status_code == 200
    feature.refresh_from_db()
    assert feature.level_table == {}
