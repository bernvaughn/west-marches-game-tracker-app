"""Tests for the choose page and the sheet notice."""

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from character_build import build
from character_build.models import CharacterChoice, CharacterChoiceChange
from character_options.models import CharacterClass, Feat, FeatureOption, OptionFeature, Subclass


@pytest.fixture
def setup(club, character):
    cls = CharacterClass.objects.create(club=club, name="Fighter")
    skills = OptionFeature.objects.create(
        club=club,
        character_class=cls,
        name="Skills",
        level=1,
        choice_kind="skill",
        choice_count=2,
        choice_from=["athletics", "history", "arcana"],
        description="Pick two skills.",
    )
    arch = OptionFeature.objects.create(
        club=club,
        character_class=cls,
        name="Archetype",
        level=3,
        choice_kind="subclass",
        choice_count=1,
    )
    feat_feature = OptionFeature.objects.create(
        club=club, character_class=cls, name="Boost", level=4, choice_kind="feat", choice_count=1
    )
    Feat.objects.create(club=club, name="Tough", category="general")
    champ = Subclass.objects.create(club=club, character_class=cls, name="Champion")
    style = OptionFeature.objects.create(
        club=club, subclass=champ, name="Style", level=3, choice_kind="option", choice_count=1
    )
    FeatureOption.objects.create(feature=style, name="Archery")
    OptionFeature.objects.create(club=club, subclass=champ, name="Crit", level=3)
    character.class_option = cls
    character.level = 4
    character.save()
    return {"cls": cls, "skills": skills, "arch": arch, "feat": feat_feature, "champ": champ}


def _url(club, character):
    return reverse("character_build:choices", kwargs={"club_slug": club.slug, "pk": character.pk})


def _sheet(club, character):
    return reverse("characters:detail", kwargs={"club_slug": club.slug, "pk": character.pk})


def _post(client, club, character, feature, slot, value, note=""):
    prefix = f"pick-{feature.pk}-{slot}"
    return client.post(
        _url(club, character),
        {f"{prefix}-value": value, f"{prefix}-note": note},
    )


@pytest.mark.django_db
@pytest.mark.story("U328")
def test_page_lists_past_and_current_slots(club, character, player, login, setup):
    resp = login(player).get(_url(club, character))
    html = resp.content.decode()
    assert resp.status_code == 200
    assert "Level 1" in html and "Level 3" in html and "Level 4" in html
    assert html.count('class="wm-choice-card') == 4
    assert "Archery" not in html


@pytest.mark.django_db
@pytest.mark.story("U327")
def test_sheet_notice(club, character, player, other_player, login, setup):
    html = login(player).get(_sheet(club, character)).content.decode()
    assert "You have 4 choices to make" in html
    assert _url(club, character) in html
    assert (
        "choices to make" not in login(other_player).get(_sheet(club, character)).content.decode()
    )
    character.level = 2
    character.save()
    html = login(player).get(_sheet(club, character)).content.decode()
    assert "You have 2 choices to make" in html


@pytest.mark.django_db
@pytest.mark.story("U327")
def test_pick_saves_with_history(club, character, player, login, setup):
    resp = _post(login(player), club, character, setup["skills"], 0, "history", "for lore")
    assert resp.status_code == 302
    pick = CharacterChoice.objects.get()
    assert pick.skill == "history" and pick.note == "for lore"
    page = login(player).get(_url(club, character)).content.decode()
    assert f"By {player.display_name}" in page
    change = CharacterChoiceChange.objects.get()
    assert change.action == "made"
    assert change.by.user == player


@pytest.mark.django_db
@pytest.mark.story("U327")
def test_disallowed_value_refused(club, character, player, login, setup):
    resp = _post(login(player), club, character, setup["skills"], 0, "stealth")
    assert resp.status_code == 400
    assert 'role="alert"' in resp.content.decode()
    assert not CharacterChoice.objects.exists()


@pytest.mark.django_db
@pytest.mark.story("U327")
def test_owner_cannot_change_saved_pick(club, character, player, login, setup):
    client = login(player)
    _post(client, club, character, setup["skills"], 0, "history")
    resp = _post(client, club, character, setup["skills"], 0, "athletics")
    assert resp.status_code == 409
    assert CharacterChoice.objects.get().skill == "history"
    assert CharacterChoiceChange.objects.count() == 1


@pytest.mark.django_db
@pytest.mark.story("U329")
def test_subclass_pick_opens_features(club, character, player, login, setup):
    client = login(player)
    resp = _post(client, club, character, setup["arch"], 0, str(setup["champ"].pk))
    assert resp.status_code == 302
    names = [f.name for f in build.active_features(character)]
    assert "Crit" in names
    assert "Archery" in client.get(_url(club, character)).content.decode()


@pytest.mark.django_db
@pytest.mark.story("U327")
def test_dead_character_owner_blocked_gm_allowed(
    club, character, player, game_master, login, setup
):
    character.archived_at = timezone.now()
    character.save()
    resp = _post(login(player), club, character, setup["skills"], 0, "history")
    assert resp.status_code == 403
    assert "choices to make" not in login(player).get(_sheet(club, character)).content.decode()
    assert (
        _post(login(game_master), club, character, setup["skills"], 0, "history").status_code == 302
    )


@pytest.mark.django_db
@pytest.mark.story("U327")
def test_club_scoping(club, other_club, character, player, login, setup):
    other_member = Membership.objects.filter(club=other_club).first()
    user = other_member.user if other_member else player
    resp = login(user).get(_url(other_club, character))
    assert resp.status_code in (403, 404)
    resp = login(player).post(_url(club, character), {"defer": "999999-0"})
    assert resp.status_code == 404


@pytest.mark.django_db
@pytest.mark.story("U335")
def test_page_markup(club, character, player, login, setup):
    html = login(player).get(_url(club, character)).content.decode()
    assert html.count("<legend>") == 4
    assert html.count("<label") >= 4


@pytest.mark.story("U723")
def test_empty_choices_page_says_when_and_links_back(club, character, player, login):
    html = login(player).get(_url(club, character)).content.decode()
    panel = html[html.index('class="wm-empty"') :]
    assert "Choices appear here when a level gives your character a pick" in panel
    assert "Back to sheet" in panel
    assert f'href="{_sheet(club, character)}"' in panel
    assert "Nothing to choose" not in html
