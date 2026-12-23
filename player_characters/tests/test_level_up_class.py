"""Tests for choosing the class of each gained level (U1)."""

import pytest
from bs4 import BeautifulSoup
from django.urls import reverse

from accounts.models import Membership
from character_options.models import CharacterClass
from player_characters.models import Character, CharacterAddedClass, CharacterLevelChange

pytestmark = [pytest.mark.django_db]

LEVEL_UP = pytest.mark.story("U349")
SWITCH = pytest.mark.story("U356")
HISTORY = pytest.mark.story("U351")
LAYOUT = pytest.mark.story("U360")
STALE = "You cannot level up right now. Open your sheet again and check your XP."


def detail_url(club, character):
    return reverse("characters:detail", kwargs={"club_slug": club.slug, "pk": character.pk})


def level_up_url(club, character):
    return reverse("characters:level_up", kwargs={"club_slug": club.slug, "pk": character.pk})


@pytest.fixture
def wizard(club):
    return CharacterClass.objects.create(club=club, name="Wizard")


@pytest.fixture
def fighter4(character, char_class):
    """A Fighter 4 with enough XP for level 5."""
    Character.objects.filter(pk=character.pk).update(
        class_option=char_class, char_class="Fighter", level=4, xp=6500
    )
    character.refresh_from_db()
    return character


def post(client, club, character, level, **fields):
    data = {"level": level, "next": detail_url(club, character), **fields}
    return client.post(level_up_url(club, character), data, follow=True)


def changes(character):
    return CharacterLevelChange.objects.filter(character=character)


@LEVEL_UP
def test_single_class_form_is_unchanged(club, login, player, fighter4):
    html = login(player).get(detail_url(club, fighter4)).content.decode()
    assert "Level up to 5" in html
    assert "goes to" not in html
    assert "13 in the main ability" not in html


@LEVEL_UP
def test_form_asks_for_the_class(club, login, player, fighter4, wizard):
    html = login(player).get(detail_url(club, fighter4)).content.decode()
    assert "Level 5 goes to" in html
    assert html.index("Fighter</option>") < html.index("Wizard (new class)</option>")
    assert 'value="first" selected' in html
    assert "13 in the main ability" in html


@LEVEL_UP
@HISTORY
def test_level_up_into_first_class(club, login, player, fighter4, wizard):
    resp = post(login(player), club, fighter4, 5, class_for_5="first")
    assert STALE not in resp.content.decode()
    fighter4.refresh_from_db()
    assert fighter4.level == 5
    assert not CharacterAddedClass.objects.filter(character=fighter4).exists()
    row = changes(fighter4).get()
    assert row.kind == CharacterLevelChange.Kind.LEVEL_UP
    assert row.by.user == player


@LEVEL_UP
@HISTORY
def test_level_up_into_new_class(club, login, player, fighter4, wizard):
    resp = post(login(player), club, fighter4, 5, class_for_5=str(wizard.pk))
    html = resp.content.decode()
    assert "Level 5! Wizard 1" in html
    row = changes(fighter4).get()
    assert row.classes_after == "Fighter 4 / Wizard 1"
    assert row.by == Membership.objects.get(user=player, club=club)


@LEVEL_UP
def test_forged_class_is_refused(club, login, player, fighter4, wizard, char_class):
    from accounts.models import Club

    other = Club.objects.create(name="Other", slug="other")
    foreign = CharacterClass.objects.create(club=other, name="Cleric")
    inactive = CharacterClass.objects.create(club=club, name="Bard", is_active=False)
    client = login(player)
    for value in (str(foreign.pk), str(inactive.pk), str(char_class.pk), "abc"):
        resp = post(client, club, fighter4, 5, class_for_5=value)
        assert STALE in resp.content.decode()
    fighter4.refresh_from_db()
    assert fighter4.level == 4
    assert not changes(fighter4).exists()


@LEVEL_UP
@HISTORY
def test_two_level_jump_asks_twice(club, login, player, fighter4, wizard):
    Character.objects.filter(pk=fighter4.pk).update(xp=14000)  # level 6
    client = login(player)
    html = client.get(detail_url(club, fighter4)).content.decode()
    assert "Level 5 goes to" in html
    assert "Level 6 goes to" in html
    post(client, club, fighter4, 6, class_for_5=str(wizard.pk), class_for_6="first")
    fighter4.refresh_from_db()
    assert fighter4.level == 6
    row = changes(fighter4).get()
    assert row.classes_after == "Fighter 5 / Wizard 1"


@SWITCH
def test_switch_off_offers_added_classes_only(
    club, login, player, fighter4, wizard, club_features_off
):
    rogue = CharacterClass.objects.create(club=club, name="Rogue")
    CharacterAddedClass.objects.create(character=fighter4, character_class=wizard, levels=1)
    Character.objects.filter(pk=fighter4.pk).update(level=5, xp=14000)
    club_features_off(club, "multiclassing")
    client = login(player)
    html = client.get(detail_url(club, fighter4)).content.decode()
    assert "Level 6 goes to" in html
    assert "Wizard</option>" in html
    assert "(new class)" not in html
    assert "13 in the main ability" not in html
    resp = post(client, club, fighter4, 6, class_for_6=str(rogue.pk))
    assert STALE in resp.content.decode()
    post(client, club, fighter4, 6, class_for_6=str(wizard.pk))
    added = CharacterAddedClass.objects.get(character=fighter4)
    assert added.levels == 2


@LEVEL_UP
@HISTORY
def test_character_without_class_levels_up(club, login, player, character):
    Character.objects.filter(pk=character.pk).update(level=4, xp=6500)
    post(login(player), club, character, 5)
    character.refresh_from_db()
    assert character.level == 5
    assert changes(character).count() == 1


@LAYOUT
def test_select_has_label_and_stays_out_of_print(club, login, player, fighter4, wizard):
    html = login(player).get(detail_url(club, fighter4)).content.decode()
    soup = BeautifulSoup(html, "html.parser")
    select_id = f"id_class_for_5_{fighter4.pk}"
    assert soup.select_one(f'label[for="{select_id}"]').get_text(strip=True) == "Level 5 goes to"
    assert soup.select_one(f".no-print form#level-up select#{select_id}") is not None
