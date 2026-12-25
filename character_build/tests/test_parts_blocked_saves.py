"""The pick screen for a save-with-ability choice hides abilities already proficient."""

import pytest

from character_build import numbers
from character_build.forms_choices import PartsForm
from character_build.tests import effect_factories as factories
from character_build.tests.test_numbers import grant, hero  # noqa: F401
from character_options import effects as effect_rules

pytestmark = pytest.mark.story("U1517")

RESILIENT = {
    "id": "e1",
    "target": "ability",
    "key": "choice",
    "choose": {"count": 1, "from": [], "same_max": 1},
    "amount": "fixed",
    "value": 1,
    "cap": 20,
    "with_save": True,
}


def _keys(form):
    return [key for key, _label in form.rows[0]["options"] if key]


@pytest.mark.django_db
def test_blocked_keys_leave_the_select_and_match_the_server(club, hero):  # noqa: F811
    feat = factories._feat(club, "Resilient", [RESILIENT])
    grant(club, hero, [{"target": "save", "key": "wisdom", "amount": "proficient"}])
    blocked = numbers.blocked_part_keys(hero, feat)
    assert blocked == {"e1": {"wisdom"}}
    form = PartsForm(effect_rules.choice_effects(feat.effects), "p", None, blocked)
    assert "wisdom" not in _keys(form)
    assert "strength" in _keys(form)


@pytest.mark.django_db
def test_no_option_left_shows_a_hint(club, hero):  # noqa: F811
    feat = factories._feat(club, "Resilient", [RESILIENT])
    form = PartsForm(
        effect_rules.choice_effects(feat.effects),
        "p",
        None,
        {"e1": {"strength", "dexterity", "constitution", "intelligence", "wisdom", "charisma"}},
    )
    assert _keys(form) == []
    assert form.rows[0]["hint"] == "You already have proficiency in every save."


@pytest.mark.django_db
def test_an_effect_without_with_save_blocks_nothing(club, hero):  # noqa: F811
    asi = factories.asi_feat(club)
    assert numbers.blocked_part_keys(hero, asi) == {}
