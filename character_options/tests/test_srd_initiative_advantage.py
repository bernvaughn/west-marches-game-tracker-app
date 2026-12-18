"""The SRD features that give advantage on initiative come with that effect."""

import pytest
from django.core.management import call_command

from character_options.effects import normalize
from character_options.models import OptionFeature
from character_options.services import seed_default_options
from character_options.srd_seed import seed_srd_features
from core.models import ClubCatchUp

pytestmark = [pytest.mark.django_db, pytest.mark.story("U715")]


def _row(club, name, edition):
    return OptionFeature.objects.get(club=club, name=name, edition=edition, is_srd=True)


@pytest.fixture
def seeded(club):
    seed_default_options(club)
    seed_srd_features(club)
    return club


@pytest.mark.parametrize(
    ("name", "edition"),
    [("Feral Instinct", "2024"), ("Feral Instinct", "2014"), ("Remarkable Athlete", "2024")],
)
def test_feature_holds_the_advantage(seeded, name, edition):
    (effect,) = _row(seeded, name, edition).effects
    assert (effect["target"], effect["amount"], effect["value"]) == ("initiative", "advantage", 0)


def test_2014_remarkable_athlete_has_no_effect(seeded):
    assert _row(seeded, "Remarkable Athlete", "2014").effects == []


def test_blank_list_is_filled_again(seeded):
    row = _row(seeded, "Feral Instinct", "2024")
    row.effects = []
    row.save()
    seed_srd_features(seeded)
    row.refresh_from_db()
    assert row.effects[0]["amount"] == "advantage"


def test_club_list_is_not_overwritten(seeded):
    row = _row(seeded, "Feral Instinct", "2024")
    own = normalize([{"target": "initiative", "amount": "fixed", "value": 2}])
    row.effects = own
    row.save()
    seed_srd_features(seeded)
    row.refresh_from_db()
    assert row.effects == own


def test_seed_command_records_the_catch_up(seeded):
    call_command("seed_srd_features", club=seeded.slug, apply=True)
    assert ClubCatchUp.objects.filter(club=seeded, key="srd_initiative_advantage").exists()
