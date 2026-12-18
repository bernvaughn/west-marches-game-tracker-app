"""One look: the choices history page uses the shared header, badge and date format."""

import pytest
from django.urls import reverse
from django.utils import timezone
from django.utils.formats import date_format

from character_build import choices
from character_build.models import CharacterChoiceChange
from character_options.models import CharacterClass, OptionFeature


@pytest.fixture
def skills(club, character):
    cls = CharacterClass.objects.create(club=club, name="Fighter")
    character.class_option = cls
    character.level = 5
    character.save()
    return OptionFeature.objects.create(
        club=club,
        character_class=cls,
        name="Skills",
        choice_kind="skill",
        choice_count=2,
        choice_from=["athletics", "history", "arcana"],
    )


def _body(login, user, club, character):
    url = reverse("character_build:choices_history", args=[club.slug, character.pk])
    return login(user).get(url).content.decode()


@pytest.mark.django_db
@pytest.mark.story("U639")
def test_history_uses_page_header_back_link(club, character, game_master, login, skills):
    body = _body(login, game_master, club, character)
    assert "wm-back-link" in body
    assert f"Back to {character.name}" in body
    assert "&larr;" not in body
    assert body.count("<h1") == 1


@pytest.mark.django_db
@pytest.mark.story("U641")
def test_inactive_pick_uses_shared_badge(club, character, game_master, login, skills):
    choices.record_pick(character, skills, 0, "history", "", None)
    skills.level = 9
    skills.save()
    body = _body(login, game_master, club, character)
    assert "Not active at this level" in body
    assert "wm-badge" in body
    assert 'class="badge' not in body


@pytest.mark.django_db
@pytest.mark.story("U640")
def test_change_date_uses_site_format(club, character, game_master, login, skills):
    choices.record_pick(character, skills, 0, "history", "", None)
    change = CharacterChoiceChange.objects.get()
    expected = date_format(timezone.localtime(change.at), "DATETIME_FORMAT")
    body = _body(login, game_master, club, character)
    assert expected in body
    assert change.at.strftime("%Y-%m-%d %H:%M") not in body
