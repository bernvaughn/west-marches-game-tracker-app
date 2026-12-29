"""The waiting-choices count on the sheet and the Downtime page."""

import pytest
from django.urls import reverse

from character_build import choices
from character_options.models import CharacterClass, OptionFeature, Subclass


@pytest.fixture
def setup(club, character):
    cls = CharacterClass.objects.create(club=club, name="Fighter")
    Subclass.objects.create(club=club, character_class=cls, name="Battle Master")
    arch = OptionFeature.objects.create(
        club=club,
        character_class=cls,
        name="Archetype",
        level=3,
        choice_kind="subclass",
        choice_count=1,
    )
    boost = OptionFeature.objects.create(
        club=club,
        character_class=cls,
        name="Boost",
        level=4,
        choice_kind="feat",
        choice_count=1,
        choice_from=["general"],
    )
    character.class_option = cls
    character.level = 4
    character.save()
    return {"cls": cls, "arch": arch, "boost": boost}


def _choices_url(club, character):
    return reverse(
        "character_build:choices_deck", kwargs={"club_slug": club.slug, "pk": character.pk}
    )


def _done_url(club, character):
    return reverse(
        "character_build:choices_done", kwargs={"club_slug": club.slug, "pk": character.pk}
    )


def _sheet(client, club, character):
    url = reverse("characters:detail", kwargs={"club_slug": club.slug, "pk": character.pk})
    return client.get(url).content.decode()


def _downtime(client, club):
    return client.get(reverse("downtime:play", kwargs={"club_slug": club.slug})).content.decode()


@pytest.mark.django_db
@pytest.mark.story("U364")
@pytest.mark.story("U937")
def test_two_waiting_on_sheet_and_downtime(club, character, player, login, setup):
    choices.defer_pick(character, setup["arch"], 0, None)
    choices.defer_pick(character, setup["boost"], 0, None)
    url = _choices_url(club, character)
    sheet = _sheet(login(player), club, character)
    assert "2 choices waiting" in sheet
    assert url in sheet
    assert "choices to make" not in sheet
    done = _done_url(club, character)
    assert done in sheet
    assert "#choices-waiting" not in sheet
    down = _downtime(login(player), club)
    assert "2 level choices to decide later" in down
    assert url in down
    assert "#choices-waiting" not in down


@pytest.mark.django_db
@pytest.mark.story("U364")
def test_sheet_notice_counts_open_only(club, character, player, login, setup):
    choices.defer_pick(character, setup["boost"], 0, None)
    sheet = _sheet(login(player), club, character)
    assert "You have 1 choice to make" in sheet
    assert "1 choice waiting" in sheet
    assert "1 level choice to make · 1 to decide later" in _downtime(login(player), club)


@pytest.mark.django_db
@pytest.mark.story("U364")
def test_other_player_sees_no_count(club, character, other_player, login, setup):
    choices.defer_pick(character, setup["boost"], 0, None)
    sheet = _sheet(login(other_player), club, character)
    assert "waiting" not in sheet
    assert "choice to make" not in sheet


@pytest.mark.django_db
@pytest.mark.story("U364")
def test_game_master_sees_count(club, character, game_master, login, setup):
    choices.defer_pick(character, setup["boost"], 0, None)
    assert "1 choice waiting" in _sheet(login(game_master), club, character)


@pytest.mark.django_db
@pytest.mark.story("U364")
def test_nothing_pending_no_count(club, character, player, login, setup):
    character.level = 0
    character.save()
    sheet = _sheet(login(player), club, character)
    assert "choice waiting" not in sheet and "choices waiting" not in sheet
    assert "to make" not in sheet
    assert (
        "waiting" not in _downtime(login(player), club).split("<h2>Downtime actions</h2>")[1][:600]
    )
