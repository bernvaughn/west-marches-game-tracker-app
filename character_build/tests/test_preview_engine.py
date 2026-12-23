"""Input, scope and read-only guarantees for the preview entry point."""

from dataclasses import replace
from urllib.parse import urlencode

import pytest
from django.db import connection
from django.http import QueryDict
from django.test.utils import CaptureQueriesContext

from character_build import build
from character_build.models import CharacterChoice, ClubAbilityRules, HitPointLevel
from character_build.preview import (
    ChoicePick,
    ClassPick,
    PreviewError,
    PreviewInput,
    PreviewWriteError,
    Scope,
    from_params,
    preview_sheet,
    to_params,
)
from character_options.models import Background, CharacterClass, OptionFeature, Subclass
from character_options.services import seed_default_options
from character_options.srd_seed import seed_srd_features
from player_characters.models import Character

pytestmark = pytest.mark.story("U829")


@pytest.mark.django_db
def test_preview_uses_read_only_sql(club):
    seed_default_options(club)
    seed_srd_features(club, editions=("2024",))
    cleric = CharacterClass.objects.get(club=club, name="Cleric")
    wizard = CharacterClass.objects.get(club=club, name="Wizard")
    background = Background.objects.get(club=club, name="Acolyte")
    feature = OptionFeature.objects.get(background=background, name="Ability Scores")
    inp = PreviewInput(
        (ClassPick(cleric.pk, 3), ClassPick(wizard.pk, 2)),
        background_id=background.pk,
        choices=(
            ChoicePick(
                feature.pk, parts={feature.effects[0]["id"]: ["wisdom"] * 2 + ["intelligence"]}
            ),
        ),
    )

    models = (Character, CharacterChoice, HitPointLevel)
    before = [model.objects.count() for model in models]
    with CaptureQueriesContext(connection) as captured:
        sheet = preview_sheet(club, inp, scope=Scope.STAFF)
    assert captured.captured_queries
    assert all(row["sql"].lstrip().upper().startswith("SELECT") for row in captured)
    assert [model.objects.count() for model in models] == before
    assert sheet.spellcasting["slots"]["levels"] == {"1": 4, "2": 3, "3": 2}
    assert sheet.abilities["total"]["wisdom"] == 12
    assert sheet.warnings == ()


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("sql", ["UPDATE", "SAVEPOINT"])
def test_runtime_write_guard(club, monkeypatch, sql):
    cls = CharacterClass.objects.create(club=club, name="Guard class", hit_die=8)

    def assemble(*args):
        if sql == "UPDATE":
            CharacterClass.objects.filter(pk=cls.pk).update(name="Changed")
        else:
            with connection.cursor() as cursor:
                cursor.execute("SAVEPOINT preview_probe")

    monkeypatch.setattr(build, "assemble", assemble)
    with pytest.raises(PreviewWriteError, match="SELECT"):
        preview_sheet(club, PreviewInput((ClassPick(cls.pk, 1),)), scope=Scope.STAFF)
    cls.refresh_from_db()
    assert cls.name == "Guard class"


def test_params_round_trip():
    inp = PreviewInput(
        (ClassPick(3, 5, 12), ClassPick(7, 2)),
        species_id=2,
        background_id=4,
        choices=(
            ChoicePick(40, parts={"e1": ["strength", "dexterity"]}),
            ChoicePick(41, 0, "athletics"),
            ChoicePick(55, 0, "9", {"e2": ["charisma"]}),
        ),
    )
    params = to_params(inp)
    query = QueryDict(urlencode(params, doseq=True))
    assert from_params(query) == from_params(params) == inp
    assert to_params(from_params(query)) == params
    assert from_params(QueryDict("class=3:1&str=&ignore=1")).scores["strength"] == 10
    with pytest.raises(PreviewError):
        from_params(QueryDict("class=3:bad"))


@pytest.mark.django_db
def test_scope_and_invalid_picks(club, other_club, monkeypatch):
    first = CharacterClass.objects.create(club=club, name="First", hit_die=10)
    second = CharacterClass.objects.create(club=club, name="Second", hit_die=8)
    foreign = CharacterClass.objects.create(club=other_club, name="Foreign")
    archived = Subclass.objects.create(
        club=club, name="Archived Path", character_class=first, is_active=False
    )
    OptionFeature.objects.create(
        club=club,
        name="Path",
        character_class=first,
        choice_kind="subclass",
        choice_count=1,
    )
    skills = OptionFeature.objects.create(
        club=club,
        name="Early Skills",
        character_class=first,
        choice_kind="skill",
        choice_count=1,
        choice_from=["athletics"],
    )
    late = OptionFeature.objects.create(
        club=club,
        name="Late Skills",
        character_class=first,
        level=10,
        choice_kind="skill",
        choice_count=1,
    )
    inp = PreviewInput(
        (ClassPick(first.pk, 3, archived.pk), ClassPick(second.pk, 2)),
        choices=(ChoicePick(skills.pk, value="history"), ChoicePick(late.pk, value="history")),
    )
    staff = preview_sheet(club, inp, scope=Scope.STAFF)
    assert staff.class_levels[0]["subclass_id"] == archived.pk
    assert staff.total_level == 5
    monkeypatch.setattr("character_build.preview.multiclassing_enabled", lambda club: False)
    player = preview_sheet(club, inp, scope=Scope.PLAYER)
    assert player.class_levels[0]["subclass_id"] is None
    assert player.total_level == 3
    assert player.ac == 10
    assert all(
        any(name in warning for warning in player.warnings)
        for name in ("Archived Path", "Multiclassing", "Early Skills", "Late Skills")
    )
    for pk in (foreign.pk, foreign.pk + 999):
        with pytest.raises(PreviewError, match="No such option: character class"):
            preview_sheet(club, replace(inp, classes=(ClassPick(pk, 1),)), scope=Scope.STAFF)


@pytest.mark.django_db
def test_player_edition_and_score_rules(club):
    current = CharacterClass.objects.create(club=club, name="Current", edition="2024", hit_die=8)
    legacy = CharacterClass.objects.create(club=club, name="Legacy", edition="2014", hit_die=8)
    inp = PreviewInput((ClassPick(current.pk, 1), ClassPick(legacy.pk, 1)), edition="2014")
    sheet = preview_sheet(club, inp, scope=Scope.PLAYER)
    assert sheet.total_level == 1
    assert any("Legacy" in warning for warning in sheet.warnings)
    ClubAbilityRules.objects.create(club=club, array_on=False, point_buy_on=False, free_on=False)
    with pytest.raises(PreviewError, match="enabled"):
        preview_sheet(club, inp, scope=Scope.PLAYER)
    rolled = replace(inp, ability_method="roll")
    assert preview_sheet(club, rolled, scope=Scope.PLAYER).total_level == 1
    with pytest.raises(PreviewError, match="3 to 18"):
        preview_sheet(club, replace(rolled, scores={"strength": 19}), scope=Scope.PLAYER)


@pytest.mark.story("U990")
def test_broken_pick_says_what_to_do():
    with pytest.raises(PreviewError, match="The pick part of this link is broken. Start the"):
        from_params(QueryDict("class=3:1&pick=1:2"))
