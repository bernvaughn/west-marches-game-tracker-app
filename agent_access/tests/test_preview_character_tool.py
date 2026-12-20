"""The preview_character tool builds a sheet from plain input and saves nothing (story A115)."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from accounts.models import Membership
from agent_access.mcp.server import AgentContext, ToolError
from agent_access.mcp.tools_preview import preview_character
from character_build.models import CharacterChoice, HitPointLevel
from character_options.models import Background, CharacterClass, OptionFeature, Subclass
from character_options.services import seed_default_options
from character_options.srd_seed import seed_srd_features
from player_characters.models import Character
from spells.tests.factories import caster

pytestmark = [pytest.mark.django_db, pytest.mark.story("A115")]


@pytest.fixture
def ctx(club):
    return AgentContext(connection=None, user=None, club=club)


@pytest.fixture
def srd(club):
    seed_default_options(club)
    seed_srd_features(club, editions=("2024",))
    return {cls.name: cls for cls in CharacterClass.objects.filter(club=club)}


@pytest.fixture
def evoker(srd):
    return Subclass.objects.get(character_class=srd["Wizard"], name="Evoker", edition="2024")


def _build(srd, evoker, level):
    return [{"class_id": srd["Wizard"].pk, "level": level, "subclass_id": evoker.pk}]


@pytest.mark.parametrize(("level", "top_slot"), [(3, 2), (5, 3), (11, 6)])
def test_class_and_subclass_at_levels(ctx, srd, evoker, level, top_slot):
    result = preview_character(ctx, classes=_build(srd, evoker, level))
    assert result["total_level"] == level
    assert result["warnings"] == []
    assert result["class_levels"][0]["level"] == level
    assert result["class_levels"][0]["subclass_name"] == "Evoker"
    assert "Evocation Savant" in {row["name"] for row in result["features"]}
    assert max(int(key) for key in result["spellcasting"]["slots"]["levels"]) == top_slot
    assert result["input"]["classes"][0]["level"] == level


def test_scores_merge_onto_all_tens(ctx, srd):
    result = preview_character(
        ctx, classes=[{"class_id": srd["Fighter"].pk, "level": 1}], scores={"strength": 16}
    )
    assert result["input"]["scores"]["strength"] == 16
    assert result["input"]["scores"]["wisdom"] == 10


@pytest.fixture
def saved(club, player, srd):
    background = Background.objects.get(club=club, name="Acolyte")
    return caster(
        club,
        Membership.objects.get(user=player, club=club),
        [(srd["Cleric"], 3)],
        background_option=background,
        ability_method="point_buy",
        strength=8,
        wisdom=15,
    )


def test_from_character_with_override(ctx, saved, srd):
    result = preview_character(ctx, from_character_id=saved.pk)
    assert result["total_level"] == 3
    assert result["input"]["background_id"] == saved.background_option_id
    assert result["input"]["ability_method"] == "point_buy"

    result = preview_character(
        ctx,
        from_character_id=saved.pk,
        classes=[{"class_id": srd["Cleric"].pk, "level": 5}],
        scores={"strength": 14},
    )
    assert result["total_level"] == 5
    assert result["input"]["scores"]["strength"] == 14
    assert result["input"]["scores"]["wisdom"] == 15
    assert result["input"]["background_id"] == saved.background_option_id
    assert result["input"]["ability_method"] == "point_buy"


def test_other_club_and_unknown_character_give_same_error(ctx, other_club, player):
    foreign = Character.objects.create(
        club=other_club, owner=Membership.objects.create(user=player, club=other_club), name="Far"
    )
    messages = []
    for pk in (foreign.pk, foreign.pk + 9999):
        with pytest.raises(ToolError) as caught:
            preview_character(ctx, from_character_id=pk)
        messages.append(str(caught.value).replace(str(pk), "N"))
    assert messages[0] == messages[1]
    assert "No character with id" in messages[0]


def test_other_club_and_unknown_class_give_same_error(ctx, other_club):
    seed_default_options(other_club)
    foreign = CharacterClass.objects.filter(club=other_club).first()
    messages = []
    for pk in (foreign.pk, 2**40):
        with pytest.raises(ToolError) as caught:
            preview_character(ctx, classes=[{"class_id": pk, "level": 1}])
        messages.append(str(caught.value).replace(str(pk), "N"))
    assert messages[0] == messages[1]
    assert "No such option" in messages[0]


def test_invalid_pick_gives_warning(ctx, srd):
    cleric = srd["Cleric"]
    feature = OptionFeature.objects.get(character_class=cleric, choice_kind="skill", edition="2024")
    result = preview_character(
        ctx,
        classes=[{"class_id": cleric.pk, "level": 1}],
        choices=[{"feature_id": feature.pk, "slot": 0, "value": "acrobatics"}],
    )
    assert result["total_level"] == 1
    assert any(feature.name in warning for warning in result["warnings"])


def test_no_writes(ctx, saved, srd):
    feature = OptionFeature.objects.get(
        character_class=srd["Cleric"], choice_kind="skill", edition="2024"
    )
    counts = (
        Character.objects.count(),
        CharacterChoice.objects.count(),
        HitPointLevel.objects.count(),
    )
    with CaptureQueriesContext(connection) as queries:
        preview_character(
            ctx,
            from_character_id=saved.pk,
            choices=[{"feature_id": feature.pk, "slot": 0, "value": "history"}],
        )
    assert queries.captured_queries
    assert all(q["sql"].lstrip().upper().startswith("SELECT") for q in queries.captured_queries)
    assert counts == (
        Character.objects.count(),
        CharacterChoice.objects.count(),
        HitPointLevel.objects.count(),
    )


def test_classes_required_without_character(ctx):
    with pytest.raises(ToolError, match="Give classes or from_character_id"):
        preview_character(ctx)


def test_unknown_score_key(ctx, srd):
    with pytest.raises(ToolError, match="Unknown score"):
        preview_character(
            ctx, classes=[{"class_id": srd["Fighter"].pk, "level": 1}], scores={"str": 12}
        )
