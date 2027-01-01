"""MCP tools read a character's classes (A80)."""

import pytest

from accounts.models import Membership
from character_options.models import CharacterClass
from player_characters.models import Character, CharacterAddedClass

pytestmark = [pytest.mark.django_db, pytest.mark.story("A80")]


def sc(mcp, secret, tool, **args):
    status, result = mcp(secret, tool, **args)
    assert status == 200 and not result.get("isError"), result
    return result["structuredContent"]


@pytest.fixture
def wizard(club):
    return CharacterClass.objects.create(club=club, name="Wizard")


@pytest.fixture
def owner(club, player):
    return Membership.objects.get(user=player, club=club)


def _make(club, owner, name, **kw):
    return Character.objects.create(club=club, owner=owner, name=name, **kw)


def test_get_character_single_class(mcp, gm_connection, character, char_class):
    character.class_option = char_class
    character.char_class = "Fighter"
    character.level = 3
    character.save()
    data = sc(mcp, gm_connection[1], "get_character", character_id=character.pk)
    assert data["classes"] == [
        {"class_id": char_class.pk, "class_name": "Fighter", "level": 3, "is_first": True}
    ]
    assert data["class_summary"] == "Fighter"
    assert data["level"] == 3
    assert data["char_class"] == "Fighter"


def test_get_character_custom_class(mcp, gm_connection, character):
    character.char_class = "Witch"
    character.level = 2
    character.save()
    data = sc(mcp, gm_connection[1], "get_character", character_id=character.pk)
    assert data["classes"] == [
        {"class_id": None, "class_name": "Witch", "level": 2, "is_first": True}
    ]
    assert data["class_summary"] == "Witch"


def test_get_character_multiclass(mcp, gm_connection, character, char_class, wizard):
    character.class_option = char_class
    character.char_class = "Fighter"
    character.level = 5
    character.save()
    CharacterAddedClass.objects.create(character=character, character_class=wizard, levels=2)
    data = sc(mcp, gm_connection[1], "get_character", character_id=character.pk)
    assert [(r["class_name"], r["level"], r["is_first"]) for r in data["classes"]] == [
        ("Fighter", 3, True),
        ("Wizard", 2, False),
    ]
    assert data["classes"][1]["class_id"] == wizard.pk
    assert data["class_summary"] == "Fighter 3 / Wizard 2"
    assert data["level"] == 5
    assert data["char_class"] == "Fighter"


def test_get_character_no_class(mcp, gm_connection, character):
    data = sc(mcp, gm_connection[1], "get_character", character_id=character.pk)
    assert data["classes"] == []
    assert data["class_summary"] == ""


def test_get_character_other_club_unchanged(mcp, other_club_gm_connection, character):
    status, result = mcp(other_club_gm_connection[1], "get_character", character_id=character.pk)
    assert result.get("isError")


def test_list_characters_rows(
    mcp, club, other_club, gm_connection, owner, char_class, wizard, other_club_gm_connection
):
    _make(club, owner, "Single", level=3, class_option=char_class, char_class="Fighter")
    _make(club, owner, "Custom", level=2, char_class="Witch")
    multi = _make(club, owner, "Multi", level=5, class_option=char_class, char_class="Fighter")
    CharacterAddedClass.objects.create(character=multi, character_class=wizard, levels=2)
    other_owner = Membership.objects.get(user=other_club_gm_connection[0].user, club=other_club)
    _make(other_club, other_owner, "Elsewhere", level=1, char_class="Monk")
    rows = {r["name"]: r for r in sc(mcp, gm_connection[1], "list_characters")["characters"]}
    assert "Elsewhere" not in rows
    assert (rows["Single"]["level"], rows["Single"]["class_summary"]) == (3, "Fighter")
    assert (rows["Custom"]["level"], rows["Custom"]["class_summary"]) == (2, "Witch")
    assert (rows["Multi"]["level"], rows["Multi"]["class_summary"]) == (
        5,
        "Fighter 3 / Wizard 2",
    )


def test_list_characters_query_count_fixed(
    mcp, club, gm_connection, owner, char_class, wizard, django_assert_max_num_queries
):
    def add(n):
        for i in range(n):
            c = _make(club, owner, f"M{n}{i}", level=4, class_option=char_class, char_class="F")
            CharacterAddedClass.objects.create(character=c, character_class=wizard, levels=1)

    add(1)
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    secret = gm_connection[1]
    with CaptureQueriesContext(connection) as small:
        sc(mcp, secret, "list_characters")
    add(4)
    with django_assert_max_num_queries(len(small.captured_queries)):
        sc(mcp, secret, "list_characters")


@pytest.mark.story("U2487")
def test_class_summary_shows_subclass(mcp, gm_connection, character, char_class):
    from character_build.models import CharacterChoice
    from character_options.models import OptionFeature, Subclass

    character.class_option = char_class
    character.char_class = "Fighter"
    character.level = 3
    character.save()
    sub = Subclass.objects.create(club=character.club, character_class=char_class, name="Champion")
    feature = OptionFeature.objects.create(
        club=character.club,
        character_class=char_class,
        name="Archetype",
        level=3,
        choice_kind="subclass",
        choice_count=1,
    )
    CharacterChoice.objects.create(character=character, feature=feature, slot=0, subclass=sub)
    data = sc(mcp, gm_connection[1], "get_character", character_id=character.pk)
    assert data["class_summary"] == "Fighter (Champion)"
    assert data["char_class"] == "Fighter"
    rows = sc(mcp, gm_connection[1], "list_characters")["characters"]
    assert [r["class_summary"] for r in rows if r["id"] == character.pk] == ["Fighter (Champion)"]
