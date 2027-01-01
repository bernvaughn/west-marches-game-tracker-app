"""The class text with the subclass (U2487)."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from accounts.models import Membership
from character_build.models import CharacterChoice
from character_options.models import CharacterClass, OptionFeature, Subclass
from player_characters.classes import (
    class_summary,
    class_summary_with_subclass,
    prefetch_classes,
)
from player_characters.models import Character, CharacterAddedClass, CharacterLevelChange

pytestmark = [pytest.mark.django_db, pytest.mark.story("U2487")]


def _pick(character, klass, name):
    sub = Subclass.objects.create(club=character.club, character_class=klass, name=name)
    feature = OptionFeature.objects.create(
        club=character.club,
        character_class=klass,
        name=f"{name} feature",
        level=3,
        choice_kind="subclass",
        choice_count=1,
    )
    CharacterChoice.objects.create(character=character, feature=feature, slot=0, subclass=sub)
    return sub


@pytest.fixture
def barb(club, player):
    klass = CharacterClass.objects.create(club=club, name="Barbarian")
    owner = Membership.objects.get(user=player, club=club)
    c = Character.objects.create(
        club=club, owner=owner, name="Bo", class_option=klass, char_class="Barbarian", level=3
    )
    return c, klass


def test_one_class_without_and_with_subclass(barb):
    c, klass = barb
    assert class_summary_with_subclass(c) == "Barbarian"
    _pick(c, klass, "Path of the World Tree")
    assert class_summary_with_subclass(c) == "Barbarian (Path of the World Tree)"


def test_two_classes_one_subclass(barb):
    c, klass = barb
    wiz = CharacterClass.objects.create(club=c.club, name="Wizard")
    CharacterAddedClass.objects.create(character=c, character_class=wiz, levels=1)
    c.level = 5
    c.save()
    _pick(c, klass, "Berserker")
    assert class_summary_with_subclass(c) == "Barbarian 4 (Berserker) / Wizard 1"


def test_custom_class_has_no_subclass(club, player):
    owner = Membership.objects.get(user=player, club=club)
    c = Character.objects.create(club=club, owner=owner, name="W", char_class="Witch", level=2)
    assert class_summary_with_subclass(c) == "Witch"


def test_no_class(club, player):
    owner = Membership.objects.get(user=player, club=club)
    c = Character.objects.create(club=club, owner=owner, name="N")
    assert class_summary_with_subclass(c) == ""


def test_pick_for_class_no_longer_held_is_ignored(barb):
    c, _ = barb
    wiz = CharacterClass.objects.create(club=c.club, name="Wizard")
    _pick(c, wiz, "Evoker")
    assert class_summary_with_subclass(c) == "Barbarian"


def test_pick_adds_no_level_change_and_plain_summary(barb):
    c, klass = barb
    before = CharacterLevelChange.objects.count()
    _pick(c, klass, "Berserker")
    assert CharacterLevelChange.objects.count() == before
    assert class_summary(c) == "Barbarian"


def test_no_query_after_prefetch(barb):
    c, klass = barb
    _pick(c, klass, "Berserker")
    loaded = list(prefetch_classes(Character.objects.filter(pk=c.pk)))
    with CaptureQueriesContext(connection) as ctx:
        assert class_summary_with_subclass(loaded[0]) == "Barbarian (Berserker)"
    assert len(ctx) == 0
