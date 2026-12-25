"""Tests for the all skills key and the proficiency or Expertise amount."""

import pytest

from character_build import build
from character_build.models import CharacterChoice
from character_build.tests import effect_factories as factories
from character_build.tests.test_numbers import grant, hero, pick  # noqa: F401
from character_options import effects, rules

STORY = "U1463"
pytestmark = pytest.mark.story(STORY)

ALL = {"id": "e1", "target": "skill", "key": "all", "amount": "proficient"}
KEEN = {
    "id": "e1",
    "target": "skill",
    "key": "choice",
    "amount": "proficient_or_expertise",
    "choose": {"count": 1, "from": ["arcana", "history"], "same_max": 1},
}


def errors(effect):
    return effects.effect_errors([effect], source_kind="feat")


def test_both_shapes_are_valid():
    assert errors(ALL) == []
    assert errors(KEEN) == []


@pytest.mark.parametrize(
    "bad",
    [
        {**ALL, "target": "save"},
        {**ALL, "amount": "expertise"},
        {**ALL, "condition": "while_on"},
        {**KEEN, "target": "save"},
        {**KEEN, "key": "all", "choose": None},
        {**KEEN, "condition": "while_on"},
        {**KEEN, "value": 1},
    ],
)
def test_bad_shapes_are_refused(bad):
    bad = {k: v for k, v in bad.items() if v is not None}
    assert errors(bad)


def test_describe():
    assert effects.describe(ALL) == "Proficiency in all skills"
    fixed = {"id": "e1", "target": "skill", "key": "arcana", "amount": "proficient_or_expertise"}
    assert effects.describe(fixed) == "Proficiency in Arcana, or Expertise if already proficient"
    assert effects.describe(KEEN) == (
        "Proficiency in 1 skill, or Expertise if already proficient, from Arcana, History"
    )


@pytest.mark.django_db
def test_all_skills_names_the_feat(club, hero):  # noqa: F811
    pick(hero, factories._feat(club, "Boon of Skill", [ALL]))
    got = build.proficiencies(hero).skills
    assert set(got) == {key for key, _l, _a in rules.SKILLS}
    assert all(p.sources == ("Boon of Skill",) for p in got.values())


@pytest.mark.django_db
def test_a_proficient_skill_becomes_expertise(club, hero):  # noqa: F811
    grant(club, hero, [{"target": "skill", "key": "history", "amount": "proficient"}])
    pick(hero, factories._feat(club, "Keen Mind", [KEEN]), parts={"e1": ["history"]})
    assert build.proficiencies(hero).skills["history"].level == "expertise"


@pytest.mark.django_db
def test_a_new_skill_becomes_proficient_and_two_feats_give_expertise(club, hero):  # noqa: F811
    pick(hero, factories._feat(club, "Keen Mind", [KEEN]), parts={"e1": ["arcana"]})
    assert build.proficiencies(hero).skills["arcana"].level == "proficient"
    feature = grant(club, hero, [KEEN])
    CharacterChoice.objects.create(
        character=hero, feature=feature, slot=0, parts={"e1": ["arcana"]}
    )
    assert build.proficiencies(hero).skills["arcana"].level == "expertise"
