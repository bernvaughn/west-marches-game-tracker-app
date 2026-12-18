import pytest

from character_build.models import Character, CharacterChoice
from character_build.services import (
    load_build,
    record_pick,
    defer_pick,
    allowed_values,
)
from accounts.tests.test_seed_demo import MODELS as ACCOUNTS_MODELS
from accounts.tests.test_seed_demo import seed as accounts_seed


@pytest.mark.story("U625")
def test_character_build_demo_rows():
    club = accounts_seed(seed_demo=True)
    character_build.seed(club)

    # Borin should have picks recorded
    borin, _ = Character.objects.get_or_create(club=club, name="Borin")
    features = load_build(borin)
    assert "Fighting Style" in features or "Feat \"Defense\"" in features

    # Aria should have a deferred pick
    aria, _ = Character.objects.get_or_create(club=club, name="Aria Windrunner")
    features = load_build(aria)
    assert "Ranger Subclass" in features or any("Ranger" in f for f in features)


@pytest.mark.story("U626")
def test_character_build_second_seed_no_change():
    club = accounts_seed(seed_demo=True)
    initial_count = Character.objects.filter(club=club).count()
    character_build.seed(club)
    final_count = Character.objects.filter(club=club).count()
    # No new characters should be created
    assert initial_count == final_count