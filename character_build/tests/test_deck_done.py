"""Tests for the summary page and the deck in guided set-up."""

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from character_build.models import CharacterChoice, DeferredChoice
from character_options.models import CharacterClass, OptionFeature
from player_characters import setup as char_setup

pytestmark = pytest.mark.django_db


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
    character.setup_open = False
    character.save()
    return a, b


def _u(name, club, character, *args):
    return reverse(f"character_build:{name}", args=[club.slug, character.pk, *args])


def _pick(club, character, feature, value="athletics", note="", player=None):
    from accounts.models import Membership

    member = Membership.objects.get(pk=character.owner_id)
    return CharacterChoice.objects.create(
        character=character,
        feature=feature,
        slot=0,
        skill=value,
        note=note,
        chosen_by=member,
    )


@pytest.mark.story("U946")
def test_summary_lists_picks_and_notes(club, character, player, login, two_skills):
    a, b = two_skills
    _pick(club, character, a, "athletics", "Library card")
    html = login(player).get(_u("choices_done", club, character)).content.decode()
    assert "Skills" in html and "Library card" in html
    assert "Undo" in html and 'name="back" value="deck"' in html
    assert _u("choices_card", club, character, b.pk) in html
    assert html.count("btn btn-primary") == 1
    assert "Back to sheet" in html


@pytest.mark.story("U946")
def test_old_pick_asks_a_game_master(club, character, player, login, two_skills):
    a, _ = two_skills
    pick = _pick(club, character, a)
    CharacterChoice.objects.filter(pk=pick.pk).update(chosen_at=timezone.now() - timedelta(days=2))
    html = login(player).get(_u("choices_done", club, character)).content.decode()
    assert "Ask a game master to change this." in html
    assert "Choice history" not in html


@pytest.mark.story("U946")
def test_staff_see_history_link(club, character, game_master, login, two_skills):
    a, _ = two_skills
    _pick(club, character, a)
    html = login(game_master).get(_u("choices_done", club, character)).content.decode()
    assert _u("choices_history", club, character) in html


@pytest.mark.story("U946")
def test_set_aside_card_has_a_link(club, character, player, login, two_skills):
    a, b = two_skills
    _pick(club, character, a)
    DeferredChoice.objects.create(character=character, feature=b, slot=0)
    html = login(player).get(_u("choices_done", club, character)).content.decode()
    assert "Set aside" in html
    assert _u("choices_card", club, character, b.pk) in html


@pytest.mark.story("U947")
def test_summary_continues_in_setup(club, character, player, login, two_skills):
    a, b = two_skills
    _pick(club, character, a)
    _pick(club, character, b, "arcana")
    character.setup_open = True
    character.save()
    html = login(player).get(_u("choices_done", club, character)).content.decode()
    step = char_setup.step_after(character, "choices")
    target = step.url if step else char_setup.hub_url(character)
    assert f'href="{target}">Continue' in html
    assert "wm-setup-progress" in html
    assert html.count("btn btn-primary") == 1


@pytest.mark.story("U947")
def test_step_opens_the_deck(club, character, two_skills):
    character.setup_open = True
    character.save()
    row = next(r for r in char_setup.steps(character) if r.key == "choices")
    assert row.url == _u("choices_deck", club, character)


@pytest.mark.story("U947")
def test_last_confirm_lands_on_summary_in_setup(club, character, player, login, two_skills):
    a, b = two_skills
    character.setup_open = True
    character.save()
    DeferredChoice.objects.create(character=character, feature=b, slot=0)
    client = login(player)
    resp = client.post(
        _u("choices_pick", club, character, a.pk), {f"pick-{a.pk}-0-value": "history"}
    )
    assert resp.status_code == 302
    assert resp.url == _u("choices_deck", club, character)
    resp = client.get(resp.url)
    assert resp.url == _u("choices_done", club, character)


@pytest.mark.story("U947")
def test_deck_and_pick_pages_in_setup(club, character, player, login, two_skills):
    a, _ = two_skills
    character.setup_open = True
    character.save()
    client = login(player)
    card = client.get(_u("choices_card", club, character, a.pk)).content.decode()
    assert "wm-setup-progress" in card
    assert "Skip for now" in card and "Finish later" in card
    pick = client.get(_u("choices_pick", club, character, a.pk)).content.decode()
    assert "wm-setup-progress" in pick


@pytest.mark.story("U947")
def test_next_link_stays_the_next_card_in_setup(club, character, player, login, two_skills):
    a, b = two_skills
    character.setup_open = True
    character.save()
    html = login(player).get(_u("choices_card", club, character, a.pk)).content.decode()
    assert f'href="{_u("choices_card", club, character, b.pk)}" data-wm-deck-next' in html


@pytest.mark.story("U1079")
def test_summary_continues_a_level_up_run(club, character, player, login, two_skills):
    from player_characters import levelup

    a, b = two_skills
    _pick(club, character, a)
    _pick(club, character, b, "arcana")
    client = login(player)
    html = client.get(_u("choices_done", club, character)).content.decode()
    assert "Back to sheet" in html and ">Continue<" not in html
    session = client.session
    session[levelup.SESSION_KEY] = {str(character.pk): character.level}
    session.save()
    html = client.get(_u("choices_done", club, character)).content.decode()
    sheet = reverse("characters:detail", args=[club.slug, character.pk])
    assert f'href="{sheet}?leveled={character.level}">Continue' in html
