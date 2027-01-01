"""Pages show the subclass next to the class (U2489)."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from accounts.models import Membership
from character_build.models import CharacterChoice
from character_options.models import CharacterClass, OptionFeature, Subclass
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("U2489")]


def pick(character, klass, name):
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


def make(club, player, name, klass=None):
    owner = Membership.objects.get(user=player, club=club)
    return Character.objects.create(
        club=club, owner=owner, name=name, class_option=klass, char_class="Barbarian", level=3
    )


@pytest.fixture
def barbarian(club):
    return CharacterClass.objects.create(club=club, name="Barbarian")


def test_property_with_and_without_subclass(club, player, barbarian):
    c = make(club, player, "Bo", barbarian)
    assert c.class_summary == "Barbarian"
    pick(c, barbarian, "Path of the World Tree")
    assert c.class_summary == "Barbarian (Path of the World Tree)"


def test_custom_class_has_no_brackets(club, player):
    c = make(club, player, "Bo")
    assert c.class_summary == "Barbarian"


def test_pick_for_class_no_longer_held_is_ignored(club, player, barbarian):
    c = make(club, player, "Bo", barbarian)
    other = CharacterClass.objects.create(club=club, name="Wizard")
    pick(c, other, "Evoker")
    assert c.class_summary == "Barbarian"


def test_directory_shows_subclass(login, player, club, barbarian):
    pick(make(club, player, "Bo", barbarian), barbarian, "Path of the World Tree")
    resp = login(player).get(reverse("characters:directory", args=[club.slug]))
    assert "Barbarian (Path of the World Tree)" in resp.content.decode()


def test_sheet_header_shows_subclass(login, player, club, barbarian):
    c = make(club, player, "Bo", barbarian)
    pick(c, barbarian, "Path of the World Tree")
    resp = login(player).get(reverse("characters:detail", args=[club.slug, c.pk]))
    assert "Barbarian (Path of the World Tree)" in resp.content.decode()


def test_directory_query_count_is_flat(login, player, club, barbarian):
    client = login(player)
    url = reverse("characters:directory", args=[club.slug])

    def count():
        client.get(url)
        with CaptureQueriesContext(connection) as ctx:
            client.get(url)
        return len(ctx)

    pick(make(club, player, "A", barbarian), barbarian, "Path of the World Tree")
    one = count()
    for i in range(4):
        pick(make(club, player, f"B{i}", barbarian), barbarian, f"Path {i}")
    assert count() == one
