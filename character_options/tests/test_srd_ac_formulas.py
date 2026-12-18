"""SRD Unarmored Defense and Draconic Resilience come with their AC formulas."""

import pytest
from django.core.management import call_command

from character_options.effects import effect_errors, normalize
from character_options.models import OptionFeature
from character_options.services import seed_default_options
from character_options.srd_seed import seed_srd_features
from core.models import ClubCatchUp

pytestmark = [pytest.mark.django_db, pytest.mark.story("U732")]

OLD_HP = [{"target": "max_hp", "amount": "per_class_level", "value": 1}]


def _row(club, name, edition, class_name):
    return OptionFeature.objects.get(
        club=club, name=name, edition=edition, is_srd=True, character_class__name=class_name
    )


@pytest.fixture
def seeded(club):
    seed_default_options(club)
    seed_srd_features(club)
    return club


CASES = [
    ("Unarmored Defense", "2024", "Barbarian", "ability_mod", "constitution", "no_armor"),
    ("Unarmored Defense", "2014", "Barbarian", "ability_mod", "constitution", "no_armor"),
    ("Unarmored Defense", "2024", "Monk", "ability_mod", "wisdom", "no_armor_no_shield"),
    ("Unarmored Defense", "2014", "Monk", "ability_mod", "wisdom", "no_armor_no_shield"),
    ("Draconic Resilience", "2024", None, "ability_mod", "charisma", "no_armor"),
    ("Draconic Resilience", "2014", None, "fixed", "", "no_armor"),
]


def _find(club, name, edition, class_name):
    rows = OptionFeature.objects.filter(club=club, name=name, edition=edition, is_srd=True)
    if class_name:
        rows = rows.filter(character_class__name=class_name)
    return rows.get()


@pytest.mark.parametrize(("name", "edition", "cls", "amount", "ability", "condition"), CASES)
def test_feature_holds_the_formula(seeded, name, edition, cls, amount, ability, condition):
    row = _find(seeded, name, edition, cls)
    (effect,) = [e for e in row.effects if e["target"] == "ac_base"]
    assert effect["amount"] == amount
    assert effect.get("ability", "") == ability
    assert effect["condition"] == condition
    if amount == "fixed":
        assert effect["value"] == 3
    assert effect_errors(row.effects, source_kind="feature") == []


def test_club_list_is_not_overwritten(seeded):
    row = _find(seeded, "Unarmored Defense", "2024", "Barbarian")
    own = normalize([{"target": "initiative", "amount": "fixed", "value": 2}])
    row.effects = own
    row.save()
    seed_srd_features(seeded)
    row.refresh_from_db()
    assert row.effects == own


def test_old_draconic_list_gains_the_formula(seeded):
    row = _find(seeded, "Draconic Resilience", "2024", None)
    row.effects = normalize(OLD_HP)
    row.save()
    seed_srd_features(seeded)
    row.refresh_from_db()
    assert [e["target"] for e in row.effects] == ["max_hp", "ac_base"]


def test_edited_draconic_list_stays(seeded):
    row = _find(seeded, "Draconic Resilience", "2024", None)
    own = normalize([{"target": "max_hp", "amount": "per_class_level", "value": 2}])
    row.effects = own
    row.save()
    seed_srd_features(seeded)
    row.refresh_from_db()
    assert row.effects == own


def test_command_records_the_catch_up(seeded):
    call_command("seed_srd_features", club=seeded.slug, apply=True)
    assert ClubCatchUp.objects.filter(club=seeded, key="srd_ac_formulas").exists()
