"""Compare the public preview entry point with saved SRD builds and MCP numbers."""

import pytest

from accounts.models import Membership
from agent_access.mcp import server
from character_ac.models import CharacterAc
from character_build.hit_points import fixed_value
from character_build.models import CharacterChoice, HitPointLevel
from character_build.preview import Scope, from_character, preview_sheet, saved_sheet
from character_options.models import Background, CharacterClass, Feat, OptionFeature, Subclass
from character_options.services import seed_default_options
from character_options.srd_seed import seed_srd_features
from spells.models import FeatureSpell, Spell
from spells.tests.factories import caster

pytestmark = [pytest.mark.django_db, pytest.mark.story("U826")]


@pytest.fixture
def srd(club):
    seed_default_options(club)
    seed_srd_features(club, editions=("2024",))
    return {cls.name: cls for cls in CharacterClass.objects.filter(club=club)}


def _subclass(character, cls, name):
    subclass = Subclass.objects.get(character_class=cls, name=name, edition="2024")
    slot = OptionFeature.objects.get(character_class=cls, choice_kind="subclass", edition="2024")
    CharacterChoice.objects.create(character=character, feature=slot, subclass=subclass)
    return subclass


def _parts(source, keys):
    return {source.effects[0]["id"]: keys}


def _choices(character, cleric, background):
    ability = OptionFeature.objects.get(background=background, name="Ability Scores")
    CharacterChoice.objects.create(
        character=character,
        feature=ability,
        parts=_parts(ability, ["wisdom", "wisdom", "intelligence"]),
    )
    order = OptionFeature.objects.get(character_class=cleric, name="Divine Order", edition="2024")
    CharacterChoice.objects.create(
        character=character,
        feature=order,
        option=order.options.get(name="Thaumaturge"),
    )
    skills = OptionFeature.objects.get(character_class=cleric, choice_kind="skill", edition="2024")
    for slot, skill in enumerate(("history", "medicine")):
        CharacterChoice.objects.create(character=character, feature=skills, slot=slot, skill=skill)
    asi = OptionFeature.objects.get(
        character_class=cleric, choice_kind="feat", level=4, edition="2024"
    )
    feat = Feat.objects.get(club=character.club, name="Ability Score Improvement", edition="2024")
    CharacterChoice.objects.create(
        character=character,
        feature=asi,
        feat=feat,
        parts=_parts(feat, ["dexterity", "wisdom"]),
    )


@pytest.mark.parametrize(
    ("classes", "subclass"),
    [
        ((("Fighter", 5),), "Champion"),
        ((("Cleric", 3), ("Wizard", 2)), "Life Domain"),
        ((("Warlock", 5),), "Fiend Patron"),
        ((("Cleric", 4),), "Life Domain"),
    ],
    ids=["fighter", "multiclass", "warlock", "choices"],
)
def test_preview_matches_saved_sheet(club, player, srd, classes, subclass):
    levels = [(srd[name], level) for name, level in classes]
    first = levels[0][0]
    background = Background.objects.get(club=club, name="Acolyte")
    character = caster(
        club,
        Membership.objects.get(user=player, club=club),
        levels,
        background_option=background,
        ability_method="free",
        strength=10,
        dexterity=13,
        constitution=14,
        intelligence=12,
        wisdom=16,
        charisma=14,
    )
    CharacterAc.objects.create(character=character, method="worked")
    for index, (cls, level) in enumerate(levels):
        for n in range(1 if index else 2, level + 1):
            HitPointLevel.objects.create(
                character=character,
                character_class=cls,
                class_level=n,
                die=cls.hit_die,
                method="fixed",
                value=fixed_value(cls.hit_die),
            )
    selected = _subclass(character, first, subclass)
    if subclass == "Fiend Patron":
        feature = OptionFeature.objects.filter(subclass=selected, level=3, edition="2024").first()
        spell = Spell.objects.create(club=club, name="Fiend Test Spell", level=1, edition="2024")
        FeatureSpell.objects.create(feature=feature, spell=spell, level=3)
    if classes == (("Cleric", 4),):
        _choices(character, first, background)

    preview = preview_sheet(club, from_character(character), scope=Scope.STAFF)
    assert preview == saved_sheet(character)
    output = preview.as_dict()
    actual = server.tools_character_build.build_block(character)
    assert output["spellcasting"]["slots"] == actual["spellcasting"]["slots"]
    totals = {row["target"]: row["total"] for row in actual["sheet_numbers"] if not row["key"]}
    assert preview.ac == totals["ac"]
    assert preview.max_hp == totals["max_hp"]
    assert {row["key"]: row["modifier"] for row in preview.skills} == {
        row["key"]: row["modifier"] for row in actual["skills"]
    }
    if subclass == "Fiend Patron":
        assert output["spellcasting"]["sources"][0]["granted"][0]["name"] == "Fiend Test Spell"
    if classes == (("Cleric", 4),):
        assert preview.abilities["total"]["wisdom"] == 19
        assert any(
            row["name"] == "Ability Score Improvement" and row["feat_id"]
            for row in preview.features
        )
