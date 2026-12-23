"""Limits and keys for the plain lines and rule labels of skills and weapon masteries."""

import re
from types import SimpleNamespace

import pytest

from character_build import choices
from character_build.deck import build_deck
from character_build.option_cards import card_options
from character_build.option_lines import MASTERY_LINES, SKILL_LINES
from character_options import rules
from character_options.models import CharacterClass, OptionFeature
from items import weapons
from items.models import Item


def _feature(club, cls, **kw):
    return OptionFeature.objects.create(club=club, character_class=cls, level=1, **kw)


@pytest.fixture
def cls(club, character):
    c = CharacterClass.objects.create(club=club, name="Fighter")
    character.class_option = c
    character.level = 3
    character.save()
    return c


def _card(character, feature):
    return next(c for c in build_deck(character) if c.feature == feature)


def _check_limits(line, label):
    assert line
    assert len(line.split()) <= 20
    assert len(line) <= 160
    assert line.endswith(".")
    assert len(re.findall(r"[.!?]", line)) == 1
    assert label
    assert len(label.split()) <= 5
    assert len(label) <= 40


@pytest.mark.story("U943")
def test_skill_keys_match_rules():
    assert set(SKILL_LINES) == rules.SKILL_KEYS


@pytest.mark.story("U943")
def test_mastery_keys_match_rules():
    assert set(MASTERY_LINES) == weapons.MASTERY_KEYS


@pytest.mark.story("U943")
@pytest.mark.parametrize("key", sorted(rules.SKILL_KEYS))
def test_skill_limits(key):
    _check_limits(*SKILL_LINES[key])


@pytest.mark.story("U943")
@pytest.mark.parametrize("key", sorted(weapons.MASTERY_KEYS))
def test_mastery_limits(key):
    _check_limits(*MASTERY_LINES[key])


@pytest.mark.story("U943")
def test_labels_match_rules():
    abilities = {key: ability for key, _label, ability in rules.SKILLS}
    for key, (_line, label) in SKILL_LINES.items():
        assert label == f"{abilities[key].capitalize()} skill"
    names = dict(weapons.MASTERIES)
    for key, (_line, label) in MASTERY_LINES.items():
        assert label.startswith(f"{names[key]}:")


@pytest.mark.django_db
@pytest.mark.story("U943")
def test_card_options_skill(club, character, cls):
    feature = _feature(club, cls, name="Training", choice_kind="skill", choice_count=1)
    options = card_options(character, _card(character, feature))
    assert {o.key for o in options} == rules.SKILL_KEYS
    for option in options:
        assert (option.plain_line, option.rule_label) == SKILL_LINES[option.key]


@pytest.mark.story("U943")
def test_card_options_expertise(monkeypatch):
    value = choices.AllowedValue("stealth", "Stealth", "stealth")
    feature = SimpleNamespace(choice_kind="expertise", recommended_pick="")
    monkeypatch.setattr(choices, "allowed_values", lambda *a, **k: [value])
    card = SimpleNamespace(feature=feature, open_slots=())
    (option,) = card_options(None, card)
    assert (option.plain_line, option.rule_label) == SKILL_LINES["stealth"]


@pytest.mark.django_db
@pytest.mark.story("U943")
def test_card_options_mastery(club, character, cls):
    feature = _feature(club, cls, name="Weapon Mastery", choice_kind="mastery", choice_count=1)
    longbow = Item.objects.create(
        club=club, name="Longbow", weapon_category="simple_ranged", mastery="vex"
    )
    options = card_options(character, _card(character, feature))
    assert [o.name for o in options] == [longbow.name]
    assert (options[0].plain_line, options[0].rule_label) == MASTERY_LINES["vex"]
