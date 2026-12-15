"""The edit form keeps class levels whole and records level changes."""

import pytest
from django.urls import reverse

from character_options.models import CharacterClass
from player_characters.models import Character, CharacterAddedClass, CharacterLevelChange

SAFE = pytest.mark.story("U352")
HIST = pytest.mark.story("U351")


@pytest.fixture
def wizard(club):
    return CharacterClass.objects.create(club=club, name="Wizard")


@pytest.fixture
def fighter3(character, char_class):
    character.class_option = char_class
    character.char_class = "Fighter"
    character.level = 3
    character.save()
    return character


@pytest.fixture
def multi(fighter3, wizard):
    CharacterAddedClass.objects.create(character=fighter3, character_class=wizard, levels=2)
    fighter3.level = 5
    fighter3.save()
    return fighter3


def url(club, character):
    return reverse("characters:edit", kwargs={"club_slug": club.slug, "pk": character.pk})


def post(login, user, club, character, **data):
    data = {"name": character.name, **data}
    return login(user).post(url(club, character), data)


def rows(character):
    return CharacterLevelChange.objects.filter(character=character)


@SAFE
def test_get_labels_total_level(club, login, player, multi):
    html = login(player).get(url(club, multi)).content.decode()
    assert "Total level" in html
    assert "Fighter 3 / Wizard 2. Change the split on the Classes page." in html


@SAFE
def test_get_single_class_unchanged(club, login, player, fighter3):
    html = login(player).get(url(club, fighter3)).content.decode()
    assert "Total level" not in html
    assert "Change the split" not in html


@SAFE
@pytest.mark.parametrize(
    ("data", "field"),
    [
        ({"level": "2", "char_class": "Fighter"}, "level"),
        ({"level": "", "char_class": "Fighter"}, "level"),
        ({"level": "5", "char_class": ""}, "char_class"),
        ({"level": "5", "char_class": "Wizard"}, "char_class"),
    ],
)
def test_refused_saves(club, login, player, multi, data, field):
    r = post(login, player, club, multi, **data)
    assert r.status_code == 200
    assert field in r.context["form"].errors
    multi.refresh_from_db()
    assert multi.level == 5
    assert multi.char_class == "Fighter"
    assert rows(multi).count() == 0


@HIST
def test_total_change_writes_one_row(club, login, player, multi):
    r = post(login, player, club, multi, level="6", char_class="Fighter")
    assert r.status_code == 302
    (row,) = rows(multi)
    assert row.kind == CharacterLevelChange.Kind.EDITED
    assert (row.total_before, row.total_after) == (5, 6)
    assert row.classes_before == "Fighter 3 / Wizard 2"
    assert row.classes_after == "Fighter 4 / Wizard 2"
    assert row.by.user == player


@HIST
def test_single_class_rows(club, login, player, fighter3):
    post(login, player, club, fighter3, level="3", char_class="Fighter", description="x")
    assert rows(fighter3).count() == 0
    post(login, player, club, fighter3, level="4", char_class="Fighter")
    assert rows(fighter3).count() == 1
    post(login, player, club, fighter3, level="4", char_class="Other", char_class_freetext="Bard")
    assert rows(fighter3).count() == 2


@HIST
def test_create_writes_no_row(club, login, player):
    r = login(player).post(
        reverse("characters:create", kwargs={"club_slug": club.slug}),
        {"name": "New", "level": "2"},
    )
    assert r.status_code == 302
    assert CharacterLevelChange.objects.count() == 0
    assert Character.objects.filter(name="New").exists()


@SAFE
def test_single_class_can_clear_level(club, login, player, fighter3):
    r = post(login, player, club, fighter3, level="", char_class="Fighter")
    assert r.status_code == 302
    fighter3.refresh_from_db()
    assert fighter3.level is None
