"""Tests for the choices page as a setup step."""

import pytest
from django.contrib.messages import get_messages
from django.urls import reverse

from character_build.models import DeferredChoice
from character_options.models import CharacterClass, OptionFeature
from player_characters import setup as char_setup

pytestmark = [pytest.mark.story("U808"), pytest.mark.django_db]


@pytest.fixture
def two_skills(club, character):
    cls = CharacterClass.objects.create(club=club, name="Fighter")
    a = OptionFeature.objects.create(
        club=club,
        character_class=cls,
        name="Skills",
        level=1,
        choice_kind="skill",
        choice_count=1,
        choice_from=["athletics", "history"],
    )
    b = OptionFeature.objects.create(
        club=club,
        character_class=cls,
        name="Tools",
        level=1,
        choice_kind="skill",
        choice_count=1,
        choice_from=["arcana", "history"],
    )
    character.class_option = cls
    character.level = 1
    character.setup_open = True
    character.save()
    return a, b


def _url(club, character):
    return reverse("character_build:choices", kwargs={"club_slug": club.slug, "pk": character.pk})


def _p(feature):
    return f"pick-{feature.pk}-0-value"


def _target(character):
    character.refresh_from_db()
    step = char_setup.step_after(character, "choices")
    return step.url if step else char_setup.hub_url(character)


def test_last_slot_moves_on(login, player, club, character, two_skills):
    a, b = two_skills
    client = login(player)
    DeferredChoice.objects.create(character=character, feature=b, slot=0)
    resp = client.post(_url(club, character), {_p(a): "athletics"})
    assert resp.status_code == 302
    assert resp.url == _target(character)


def test_open_slots_stay(login, player, club, character, two_skills):
    a, _ = two_skills
    client = login(player)
    resp = client.post(_url(club, character), {_p(a): "athletics"})
    assert resp.status_code == 302
    assert resp.url == _url(club, character)


def test_closed_setup_stays(login, player, club, character, two_skills):
    a, b = two_skills
    character.setup_open = False
    character.save()
    client = login(player)
    resp = client.post(_url(club, character), {_p(a): "athletics", _p(b): "arcana"})
    assert resp.url == _url(club, character)


def test_empty_save_moves_on_without_message(login, player, club, character, two_skills):
    a, b = two_skills
    client = login(player)
    for f in (a, b):
        DeferredChoice.objects.create(character=character, feature=f, slot=0)
    resp = client.post(_url(club, character), {})
    assert resp.url == _target(character)
    assert not [m for m in get_messages(resp.wsgi_request) if "Nothing to save" in str(m)]


def test_page_in_setup(login, player, club, character, two_skills):
    client = login(player)
    html = client.get(_url(club, character)).content.decode()
    assert html.count("<h1") == 1
    assert "wm-setup-progress" in html
    assert "Save and continue" in html
    assert "wm-choices-savebar" not in html
    assert html.count("btn btn-primary") == 1


def test_page_outside_setup(login, player, club, character, two_skills):
    character.setup_open = False
    character.save()
    client = login(player)
    html = client.get(_url(club, character)).content.decode()
    assert "Save choices" in html
    assert "wm-setup-progress" not in html


def test_error_summary_links_both_cards(login, player, club, character, two_skills):
    a, b = two_skills
    client = login(player)
    resp = client.post(_url(club, character), {_p(a): "nonsense", _p(b): "nonsense"})
    html = resp.content.decode()
    assert resp.status_code == 400
    assert "Fix 2 problems to save your choices." in html
    assert f'href="#slot-{a.pk}-0"' in html
    assert f'href="#slot-{b.pk}-0"' in html
