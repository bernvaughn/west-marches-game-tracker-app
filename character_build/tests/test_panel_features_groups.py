"""Tests for the feature groups, uses, chips and choice links in the features panel."""

import pytest
from django.urls import reverse

from character_build import panel_features
from character_options.models import CharacterClass, OptionFeature, Subclass


@pytest.fixture
def fighter(club):
    return CharacterClass.objects.create(club=club, name="Fighter")


@pytest.fixture
def hero(character, fighter):
    character.class_option = fighter
    character.level = 5
    character.save()
    return character


def _feature(club, fighter, **kwargs):
    kwargs.setdefault("level", 1)
    return OptionFeature.objects.create(club=club, character_class=fighter, **kwargs)


def _by_name(ctx):
    return {f.name: f for f in ctx["features"]}


@pytest.fixture
def fighter_features(club, fighter):
    _feature(club, fighter, name="Second Wind", uses_kind="fixed", uses_count=2, recharge="short")
    _feature(
        club,
        fighter,
        name="Action Surge",
        level=2,
        uses_kind="fixed",
        uses_count=1,
        recharge="short",
    )
    _feature(club, fighter, name="Fighting Style")
    sub = _feature(
        club, fighter, name="Martial Archetype", level=3, choice_kind="subclass", choice_count=1
    )
    Subclass.objects.create(club=club, character_class=fighter, name="Champion")
    return sub


@pytest.mark.django_db
@pytest.mark.story("U1650")
def test_fighter_uses_go_in_the_table_group(hero, fighter_features):
    ctx = panel_features.context(None, hero)
    views = _by_name(ctx)
    assert views["Second Wind"].group == "table"
    assert views["Second Wind"].uses_count == 2
    assert views["Action Surge"].uses_count == 1
    assert views["Second Wind"].recharge == views["Action Surge"].recharge != ""
    assert views["Fighting Style"].group == "always"
    assert views["Martial Archetype"].group == "choices"
    assert [g["title"] for g in ctx["groups"]] == [
        "Use at the table",
        "Always on",
        "Your choices",
    ]
    assert [g["count"] for g in ctx["groups"]] == [2, 1, 1]
    assert len(ctx["features"]) == 4


@pytest.mark.django_db
@pytest.mark.story("U1650")
def test_empty_group_is_left_out(club, fighter, hero):
    _feature(club, fighter, name="Fighting Style")
    assert [g["key"] for g in panel_features.context(None, hero)["groups"]] == ["always"]


@pytest.mark.django_db
@pytest.mark.story("U1650")
def test_recharge_without_uses_kind_is_not_table(club, fighter, hero):
    _feature(club, fighter, name="Rest Thing", recharge="short")
    assert _by_name(panel_features.context(None, hero))["Rest Thing"].group == "always"


@pytest.mark.django_db
@pytest.mark.story("U1650")
def test_timed_choice_is_always(club, fighter, hero):
    _feature(
        club,
        fighter,
        name="Pick Each Use",
        choice_kind="skill",
        choice_timing="use",
    )
    assert _by_name(panel_features.context(None, hero))["Pick Each Use"].group == "always"


@pytest.mark.django_db
@pytest.mark.story("U1650")
def test_unpicked_slot_links_to_the_card_for_a_user_who_can_pick(
    hero, fighter_features, rf, club, club_admin
):
    request = rf.get("/")
    request.user = club_admin
    slot = _by_name(panel_features.context(request, hero))["Martial Archetype"].slots[0]
    assert slot.url == reverse(
        "character_build:choices_card", args=[club.slug, hero.pk, fighter_features.pk]
    )
    assert slot.value == ""


@pytest.mark.django_db
@pytest.mark.story("U1650")
def test_unpicked_slot_has_no_link_without_a_request(hero, fighter_features):
    slot = _by_name(panel_features.context(None, hero))["Martial Archetype"].slots[0]
    assert slot.url == ""


@pytest.mark.django_db
@pytest.mark.story("U1650")
def test_level_chips_drop_blank_and_dash_values(club, fighter, hero):
    feature = _feature(club, fighter, name="Rage", level_table={"columns": ["A"], "rows": []})
    from character_build import feature_numbers

    assert panel_features._level_chips(
        {"Rages": 3, "Damage": "+2", "Blank": "", "Dash": "-", "Em": "—", "None": None}
    ) == (("Rages", 3), ("Damage", "+2"))
    assert feature_numbers.FeatureNumbers().uses_count is None
    assert feature.name == "Rage"


@pytest.mark.django_db
@pytest.mark.story("U1650")
def test_subclasses_sentence_is_gone(hero, fighter_features):
    ctx = panel_features.context(None, hero)
    assert "Subclasses in your club" not in str(ctx)


@pytest.mark.django_db
@pytest.mark.story("U1650")
def test_unpicked_slot_has_no_link_for_a_user_who_cannot_pick(
    hero, fighter_features, rf, other_player
):
    request = rf.get("/")
    request.user = other_player
    slot = _by_name(panel_features.context(request, hero))["Martial Archetype"].slots[0]
    assert slot.url == ""
