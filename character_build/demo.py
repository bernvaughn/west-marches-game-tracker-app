from character_build.models import Character, CharacterChoice
from character_build.services import (
    load_build,
    record_pick,
    defer_pick,
    allowed_values,
)
from accounts.tests.test_seed_demo import MODELS as ACCOUNTS_MODELS
from accounts.tests.test_seed_demo import seed as accounts_seed


def seed(club):
    # Find characters by name
    from player_characters.models import Character

    borin, _ = Character.objects.get_or_create(club=club, name="Borin")
    aria, _ = Character.objects.get_or_create(club=club, name="Aria Windrunner")

    # Borin: record pick for Fighting Style and Feat "Defense"
    features = load_build(borin)
    if "Fighting Style" in features:
        # Get allowed values for Fighting Style
        values = allowed_values(features["Fighting Style"])
        if values:
            pick_value = values[0]  # assume first allowed value
            record_pick(borin, "Fighting Style", 0, pick_value, "Holds the shield wall.", by=ACCOUNTS_MODELS["bob"])
    if "Feat \"Defense\"" in features:
        values = allowed_values(features["Feat \"Defense\"")
        if values:
            pick_value = values[0]
            record_pick(borin, "Feat \"Defense\"", 0, pick_value, "Holds the shield wall.", by=ACCOUNTS_MODELS["bob"])

    # Aria: defer pick for Ranger Subclass
    features = load_build(aria)
    if "Ranger Subclass" in features:
        values = allowed_values(features["Ranger Subclass"])
        if values:
            pick_value = values[0]
            defer_pick(aria, "Ranger Subclass", 0, pick_value, by=ACCOUNTS_MODELS["alice"])

    return None