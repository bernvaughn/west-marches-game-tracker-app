"""2024 SRD restore costs and Elemental Affinity resistance, fresh and on an existing club."""

import io

import pytest
from django.core.management import call_command

from character_options.models import FeatureOption, OptionFeature
from character_options.services import seed_default_options
from character_options.srd_seed import PREVIOUS_SRD_DESCRIPTION, seed_srd_features
from core import catch_up
from core.models import ClubCatchUp

pytestmark = [pytest.mark.django_db, pytest.mark.story("U2378")]

KEY = "srd_restore_costs"
COSTS = {
    "Intimidating Presence": {"kind": "resource", "resource": "rage", "amount": 1},
    "Holy Nimbus": {"kind": "spell_slot", "min_level": 5},
    "Dragon Wings": {"kind": "resource", "resource": "sorcery_points", "amount": 3},
    "Hurl Through Hell": {"kind": "pact_slot"},
}
OLD_NIMBUS = PREVIOUS_SRD_DESCRIPTION[("holy nimbus", "2024")]


@pytest.fixture
def seeded(club):
    seed_default_options(club)
    seed_srd_features(club)
    return club


def rows(club):
    return OptionFeature.objects.filter(club=club, edition="2024", name__in=COSTS)


def affinity(club):
    return FeatureOption.objects.filter(
        feature__club=club, feature__edition="2024", feature__name="Elemental Affinity"
    )


def test_fresh_club_has_costs_and_resistance(seeded):
    assert {r.name: r.restore_with for r in rows(seeded)} == COSTS
    nimbus = rows(seeded).get(name="Holy Nimbus")
    assert nimbus.description.endswith("Once per Long Rest, or spend a level 5 spell slot.")
    options = affinity(seeded)
    assert sorted(o.name for o in options) == ["Acid", "Cold", "Fire", "Lightning", "Poison"]
    for option in options:
        assert [(e["target"], e["key"], e["amount"]) for e in option.effects] == [
            ("resistance", option.name.lower(), "resistance")
        ]


def test_2014_rows_stay_without_costs(seeded):
    assert not OptionFeature.objects.filter(club=seeded, edition="2014").exclude(restore_with={})


def test_existing_club_is_filled_once_and_edits_stay(seeded):
    rows(seeded).update(restore_with={})
    rows(seeded).filter(name="Holy Nimbus").update(description=OLD_NIMBUS)
    affinity(seeded).update(effects=[])
    edited = rows(seeded).get(name="Dragon Wings")
    edited.srd_edited = True
    edited.save()
    ClubCatchUp.objects.filter(club=seeded, key=KEY).delete()
    call_command("seed_srd_features", club=seeded.slug, apply=True, stdout=io.StringIO())
    assert ClubCatchUp.objects.filter(club=seeded, key=KEY).exists()
    for row in rows(seeded).exclude(name="Dragon Wings"):
        assert row.restore_with == COSTS[row.name]
    edited.refresh_from_db()
    assert edited.restore_with == {}
    nimbus = rows(seeded).get(name="Holy Nimbus")
    assert nimbus.description.endswith("spend a level 5 spell slot.")
    assert all(len(o.effects) == 1 for o in affinity(seeded))

    report = seed_srd_features(seeded)
    assert report.filled == 0
    assert report.filled_effects == 0


def test_changed_description_stays(seeded):
    rows(seeded).filter(name="Holy Nimbus").update(restore_with={}, description="Our text.")
    seed_srd_features(seeded)
    nimbus = rows(seeded).get(name="Holy Nimbus")
    assert nimbus.restore_with == COSTS["Holy Nimbus"]
    assert nimbus.description == "Our text."


def test_catch_up_command():
    assert catch_up.entry_for_key(KEY).command == "seed_srd_features"
