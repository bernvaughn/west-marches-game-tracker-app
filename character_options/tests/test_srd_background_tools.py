"""The SRD Acolyte, Criminal, Sage and Soldier backgrounds grant their tool for real."""

import pytest
from django.core.management import call_command

from character_build import build, choices
from character_options import rules
from character_options.models import Background, OptionFeature
from character_options.services import seed_default_options
from character_options.srd_seed import seed_srd_features
from core.models import ClubCatchUp

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1089")]

GAMING = ["dice_set", "dragonchess_set", "playing_card_set", "three_dragon_ante_set"]


@pytest.fixture
def seeded(club):
    seed_default_options(club)
    seed_srd_features(club, editions=("2024",))
    return club


def _tool(club, background):
    return OptionFeature.objects.get(
        club=club, background__name=background, name="Tool Proficiency", edition="2024"
    )


def _old_style(club):
    OptionFeature.objects.filter(club=club, name="Tool Proficiency").update(
        grants_tools=[], choice_kind="", choice_count=0, choice_from=[]
    )


@pytest.mark.parametrize(
    ("background", "key"),
    [
        ("Acolyte", "calligraphers_supplies"),
        ("Criminal", "thieves_tools"),
        ("Sage", "calligraphers_supplies"),
    ],
)
def test_new_club_rows_hold_the_grant(seeded, background, key):
    row = _tool(seeded, background)
    assert row.grants_tools == [key]
    assert rules.feature_field_errors({"name": row.name, "level": 1, **_fields(row)}) == {}


def _fields(row):
    return {
        "grants_tools": row.grants_tools,
        "choice_kind": row.choice_kind,
        "choice_count": row.choice_count,
        "choice_count_kind": row.choice_count_kind,
        "choice_from": row.choice_from,
    }


def test_soldier_row_holds_a_gaming_set_choice(seeded):
    row = _tool(seeded, "Soldier")
    assert (row.choice_kind, row.choice_count, row.choice_from) == ("tool", 1, GAMING)
    assert row.grants_tools == []


def test_criminal_sheet_lists_thieves_tools(seeded, character):
    character.background_option = Background.objects.get(club=seeded, name="Criminal")
    character.save()
    assert "thieves_tools" in build.proficiencies(character).tools


def test_soldier_has_one_tool_slot_with_four_gaming_sets(seeded, character):
    character.background_option = Background.objects.get(club=seeded, name="Soldier")
    character.save()
    feature = _tool(seeded, "Soldier")
    assert [a.key for a in choices.allowed_values(character, feature, slot=0)] == GAMING
    choices.record_pick(character, feature, 0, "dice_set", "", None)
    assert "dice_set" in build.proficiencies(character).tools


def test_old_style_club_is_filled_once(seeded):
    _old_style(seeded)
    report = seed_srd_features(seeded, editions=("2024",))
    assert _tool(seeded, "Criminal").grants_tools == ["thieves_tools"]
    assert _tool(seeded, "Soldier").choice_from == GAMING
    assert any("filled tool proficiency for Tool Proficiency" in line for line in report.lines)
    again = seed_srd_features(seeded, editions=("2024",))
    assert not any("filled tool proficiency" in line for line in again.lines)


def test_edited_and_customised_rows_stay(seeded):
    _old_style(seeded)
    OptionFeature.objects.filter(background__name="Acolyte", name="Tool Proficiency").update(
        srd_edited=True
    )
    OptionFeature.objects.filter(background__name="Criminal", name="Tool Proficiency").update(
        grants_tools=["forgery_kit"]
    )
    OptionFeature.objects.filter(background__name="Soldier", name="Tool Proficiency").update(
        choice_kind="tool", choice_count=1, choice_from=["drum"]
    )
    seed_srd_features(seeded, editions=("2024",))
    assert _tool(seeded, "Acolyte").grants_tools == []
    assert _tool(seeded, "Criminal").grants_tools == ["forgery_kit"]
    assert _tool(seeded, "Soldier").choice_from == ["drum"]
    assert _tool(seeded, "Sage").grants_tools == ["calligraphers_supplies"]


def test_seed_command_records_the_catch_up(seeded):
    call_command("seed_srd_features", club=seeded.slug, apply=True)
    assert ClubCatchUp.objects.filter(club=seeded, key="srd_background_tools").exists()
