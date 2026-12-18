"""Tests for the Numbers section of the sheet."""

import pytest
from django.urls import reverse

from character_build import adjustments
from character_build.models import CharacterChoice
from character_build.tests import effect_factories as factories
from character_options.models import CharacterClass, OptionFeature
from player_characters import sheet

WORKING = "U627"


@pytest.fixture
def hero(club, character):
    fighter = CharacterClass.objects.create(club=club, name="Fighter")
    slot = OptionFeature.objects.create(
        club=club,
        character_class=fighter,
        name="Feat slot",
        level=1,
        choice_kind="feat",
        choice_count=1,
    )
    character.class_option = fighter
    character.level = 3
    character.strength = 18
    character.max_hp = 20
    character.armor_class = 15
    character.save()
    character.slot_feature = slot
    return character


def pick(hero, feat, **kw):
    return CharacterChoice.objects.create(
        character=hero, feature=hero.slot_feature, slot=0, feat=feat, **kw
    )


def page(client, club, hero):
    return client.get(reverse("characters:detail", args=[club.slug, hero.pk])).content.decode()


@pytest.mark.django_db
@pytest.mark.story(WORKING)
def test_section_shows_working(club, hero, player, login):
    pick(hero, factories.tough(club))
    body = page(login(player), club, hero)
    assert "Numbers" in body and "Entered by hand" in body
    assert "Tough" in body and "Max HP +2 per level" in body
    assert "Adjust number" in body


@pytest.mark.django_db
@pytest.mark.story(WORKING)
def test_pre_automation_and_conditions_say_why(club, hero, player, login):
    pick(hero, factories.tough(club), pre_automation=True)
    assert "In the hand-entered number" in page(login(player), club, hero)


@pytest.mark.django_db
@pytest.mark.story(WORKING)
def test_adjustment_line_and_adjust_button(club, hero, player, other_player, game_master, login):
    from accounts.models import Membership

    by = Membership.objects.get(user=player, club=club)
    adjustments.set_adjustment(hero, "ac", "", 1, "Magic ring", by)
    body = page(login(game_master), club, hero)
    assert "Magic ring" in body
    other = login(other_player).get(reverse("characters:detail", args=[club.slug, hero.pk]))
    if other.status_code == 200:
        assert "/numbers/" not in other.content.decode()
    assert "/numbers/ac/adjust/" in page(login(player), club, hero)


@pytest.mark.django_db
@pytest.mark.story(WORKING)
def test_blank_base_is_a_dash(club, hero, player, login):
    hero.armor_class = None
    hero.save()
    assert sheet.DASH in page(login(player), club, hero)


@pytest.mark.django_db
@pytest.mark.story(WORKING)
def test_ability_rows_show_worked_scores(club, hero):
    pick(hero, factories.asi_feat(club), parts={"e1": ["strength", "strength"]})
    row = {r["field"]: r for r in sheet.ability_rows(hero)}["strength"]
    assert row["score"] == 20 and row["modifier"] == "+5"
    groups = sheet.ability_groups(hero)
    assert groups[0]["abilities"][0]["score"] == 20


@pytest.mark.django_db
@pytest.mark.story("U735")
def test_panel_links_to_the_abilities_page(club, hero, player, login):
    link = reverse("character_build:abilities", args=[club.slug, hero.pk])
    assert ">Set ability scores</a>" in page(login(player), club, hero)
    for key in ("dexterity", "constitution", "intelligence", "wisdom", "charisma"):
        setattr(hero, key, 10)
    hero.save()
    body = page(login(player), club, hero)
    assert f'href="{link}"' in body and ">Ability scores</a>" in body
