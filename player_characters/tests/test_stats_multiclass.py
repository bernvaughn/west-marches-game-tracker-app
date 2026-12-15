"""Stats count every class (U358)."""

import pytest

from accounts.models import Membership
from character_options.models import CharacterClass
from player_characters.models import Character, CharacterAddedClass
from player_characters.stats.cards import char_class as class_card
from player_characters.stats.cards import levels as levels_card
from player_characters.stats.cards import species_class as pair_card
from player_characters.stats.data import added_class_names, stats_cache

pytestmark = [pytest.mark.story("U358"), pytest.mark.django_db]


@pytest.fixture
def wizard(club):
    return CharacterClass.objects.create(club=club, name="Wizard")


@pytest.fixture
def owner(club, player):
    return Membership.objects.get(user=player, club=club)


def _char(club, owner, name, fighter, species=None, level=1, typed=""):
    return Character.objects.create(
        club=club,
        owner=owner,
        name=name,
        class_option=None if typed else fighter,
        char_class=typed,
        species_option=species,
        level=level,
    )


def _multi(club, owner, name, fighter, wizard, species=None):
    char = _char(club, owner, name, fighter, species, level=5)
    CharacterAddedClass.objects.create(character=char, character_class=wizard, levels=2)
    return char


def test_class_card_counts_each_class(club, owner, char_class, wizard):
    _multi(club, owner, "A", char_class, wizard)
    _char(club, owner, "B", char_class)
    rows = class_card.build(club, None)["rows"]
    assert [(r["name"], r["count"]) for r in rows] == [("Fighter", 2), ("Wizard", 1)]


def test_pair_uses_first_class_only(club, owner, char_class, wizard, species):
    _multi(club, owner, "A", char_class, wizard, species)
    rows = pair_card.build(club, None)["rows"]
    assert [(r["name"], r["count"]) for r in rows] == [("Elf / Fighter", 1)]


def test_levels_card_uses_total_level(club, owner, char_class, wizard):
    _multi(club, owner, "A", char_class, wizard)
    rows = levels_card.build(club, None)["rows"]
    assert [r["level"] for r in rows] == [5]


def test_custom_first_class_counts_with_added(club, owner, char_class, wizard):
    char = _char(club, owner, "A", char_class, level=3, typed="Blood Hunter")
    CharacterAddedClass.objects.create(character=char, character_class=wizard, levels=1)
    rows = class_card.build(club, None)["rows"]
    assert {r["name"] for r in rows} == {"Blood Hunter", "Wizard"}


def test_same_class_counts_once(club, owner, char_class, wizard):
    char = _char(club, owner, "A", char_class, level=3, typed="wizard")
    CharacterAddedClass.objects.create(character=char, character_class=wizard, levels=1)
    rows = class_card.build(club, None)["rows"]
    assert [r["count"] for r in rows] == [1]


def test_archived_added_class_counts(club, owner, char_class, wizard):
    wizard.is_active = False
    wizard.save()
    _multi(club, owner, "A", char_class, wizard)
    rows = class_card.build(club, None)["rows"]
    assert {r["name"] for r in rows} == {"Fighter", "Wizard"}


def test_query_count_is_stable(club, owner, char_class, wizard, django_assert_num_queries):
    _multi(club, owner, "A", char_class, wizard)
    with stats_cache(), django_assert_num_queries(2):
        class_card.build(club, None)
    _multi(club, owner, "B", char_class, wizard)
    _multi(club, owner, "C", char_class, wizard)
    with stats_cache(), django_assert_num_queries(2):
        class_card.build(club, None)


def test_no_characters_runs_no_extra_query(club, django_assert_num_queries):
    with stats_cache(), django_assert_num_queries(1):
        assert added_class_names(club) == {}
