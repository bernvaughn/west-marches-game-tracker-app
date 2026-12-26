"""Tests for the skills and saves panel."""

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from character_build import panel_skills
from character_build.models import CharacterChoice, ProficiencyMark
from character_options.models import CharacterClass, OptionFeature


@pytest.fixture
def hero(club, character):
    cls = CharacterClass.objects.create(club=club, name="Fighter")
    OptionFeature.objects.create(
        club=club, character_class=cls, name="Saves", level=1, grants_saves=["strength"]
    )
    character.class_option = cls
    character.level = 5
    character.strength = 16
    character.dexterity = 10
    character.save()
    return character


def _rows(ctx):
    return {r.key: r for r in ctx["save_rows"]}, {r.key: r for r in ctx["skill_rows"]}


class Req:
    def __init__(self, user):
        self.user = user


@pytest.mark.django_db
@pytest.mark.story("U323")
def test_grant_gives_a_save(hero, player):
    saves, _ = _rows(panel_skills.context(Req(player), hero))
    assert saves["strength"].modifier_text == "+6"
    assert saves["strength"].sources == ("Saves",)
    assert saves["dexterity"].modifier_text == "+0"


@pytest.mark.django_db
@pytest.mark.story("U323")
def test_skill_pick_and_expertise(hero, club, player):
    cls = hero.class_option
    pick = OptionFeature.objects.create(
        club=club,
        character_class=cls,
        name="Skills",
        level=1,
        choice_kind="skill",
        choice_count=1,
        choice_from=["athletics"],
    )
    exp = OptionFeature.objects.create(
        club=club,
        character_class=cls,
        name="Expert",
        level=1,
        choice_kind="expertise",
        choice_count=1,
    )
    CharacterChoice.objects.create(character=hero, feature=pick, slot=0, skill="athletics")
    _, skills = _rows(panel_skills.context(Req(player), hero))
    assert skills["athletics"].modifier_text == "+6"
    CharacterChoice.objects.create(character=hero, feature=exp, slot=0, skill="athletics")
    _, skills = _rows(panel_skills.context(Req(player), hero))
    assert skills["athletics"].modifier_text == "+9"
    assert skills["athletics"].expertise


@pytest.mark.django_db
@pytest.mark.story("U324")
def test_marks_change_modifiers(hero, player):
    ProficiencyMark.objects.create(character=hero, kind="skill", key="stealth", level="proficient")
    ProficiencyMark.objects.create(
        character=hero, kind="skill", key="acrobatics", level="expertise"
    )
    _, skills = _rows(panel_skills.context(Req(player), hero))
    assert skills["stealth"].modifier_text == "+3"
    assert skills["acrobatics"].modifier_text == "+6"
    assert skills["stealth"].sources == ("Marked by hand",)


@pytest.mark.django_db
@pytest.mark.story("U323")
def test_blank_score_and_blank_level(hero, player):
    hero.dexterity = None
    hero.level = None
    ctx = panel_skills.context(Req(player), hero)
    saves, skills = _rows(ctx)
    assert skills["acrobatics"].modifier_text == "—"
    assert saves["dexterity"].modifier_text == "—"
    assert ctx["bonus"] == 2 and ctx["level_blank"]


@pytest.mark.django_db
@pytest.mark.story("U323")
@pytest.mark.story("U334")
def test_sheet_renders_the_box(hero, club, player, login):
    ProficiencyMark.objects.create(character=hero, kind="skill", key="stealth", level="expertise")
    url = reverse("characters:detail", args=[club.slug, hero.pk])
    html = login(player).get(url).content.decode()
    assert 'id="sheet-skills"' in html
    assert html.count('class="wm-save-cell"') == 6
    assert html.count("wm-skill-row") == 36
    assert "Proficiency bonus +3" in html
    assert "Expertise" in html and "Proficient" in html and "Marked by hand" in html
    assert "Edit proficiencies" in html
    assert 'hx-swap="innerHTML"' in html


@pytest.mark.django_db
@pytest.mark.story("U323")
def test_blank_level_note_on_sheet(hero, club, player, login):
    hero.level = None
    hero.save()
    url = reverse("characters:detail", args=[club.slug, hero.pk])
    assert "Level not set. Showing level 1." in login(player).get(url).content.decode()


@pytest.mark.django_db
@pytest.mark.story("U324")
def test_who_can_edit(hero, club, player, other_player, game_master, club_admin):
    assert panel_skills.context(Req(player), hero)["can_edit_marks"]
    assert panel_skills.context(Req(game_master), hero)["can_edit_marks"]
    assert panel_skills.context(Req(club_admin), hero)["can_edit_marks"]
    assert not panel_skills.context(Req(other_player), hero)["can_edit_marks"]
    assert not panel_skills.context(None, hero)["can_edit_marks"]
    hero.archived_at = timezone.now()
    hero.save()
    assert not panel_skills.context(Req(player), hero)["can_edit_marks"]
    assert Membership.objects.filter(user=game_master, club=club).exists()


@pytest.mark.django_db
@pytest.mark.story("U1556")
def test_context_splits_trained_groups_and_passives(hero, club, player):
    for key in ("athletics", "stealth", "arcana", "history"):
        ProficiencyMark.objects.create(character=hero, kind="skill", key=key, level="proficient")
    hero.wisdom = hero.intelligence = 10
    hero.save()
    ctx = panel_skills.context(Req(player), hero)
    assert len(ctx["trained_rows"]) == 4
    assert len(ctx["more_rows"]) == 14
    assert [g["key"] for g in ctx["skill_groups"]] == [
        "strength",
        "dexterity",
        "intelligence",
        "wisdom",
        "charisma",
    ]
    assert sum(len(g["rows"]) for g in ctx["skill_groups"]) == 18
    assert [p["label"] for p in ctx["passive_rows"]] == ["Perception", "Insight", "Investigation"]
    assert ctx["passive_rows"][0]["value"] == "10"
    assert ctx["passive_rows"][2]["value"] == "10"


@pytest.mark.django_db
@pytest.mark.story("U1556")
def test_blank_score_gives_dash_passives(club, character, player):
    character.wisdom = None
    character.save()
    ctx = panel_skills.context(Req(player), character)
    assert ctx["passive_rows"][0]["value"] == "—"
    assert ctx["passive_rows"][1]["value"] == "—"


@pytest.mark.django_db
@pytest.mark.story("U1556")
def test_sheet_puts_saves_between_abilities_and_skills(hero, club, player, login):
    for key in ("athletics", "stealth", "arcana", "history"):
        ProficiencyMark.objects.create(character=hero, kind="skill", key=key, level="proficient")
    url = reverse("characters:detail", args=[club.slug, hero.pk])
    html = login(player).get(url).content.decode()
    assert (
        html.index('id="sheet-abilities"')
        < html.index('id="sheet-saves"')
        < html.index('id="sheet-skills"')
    )
    assert "14 more skills" in html
    assert "Passive" in html and "Investigation" in html
    by_ability = html[html.index("wm-skills-by-ability") :]
    for label in ("Athletics", "Stealth", "Arcana", "Survival"):
        assert label in by_ability
