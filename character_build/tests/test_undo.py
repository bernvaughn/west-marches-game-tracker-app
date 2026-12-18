# ruff: noqa: F811
"""Tests for undoing a pick."""

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from character_build import choices, undo
from character_build.models import CharacterChoice, CharacterChoiceChange
from character_build.tests import effect_factories as factories
from character_build.tests.test_numbers import hero  # noqa: F401

UNDO = "U632"


def _url(name, club, character, *args):
    return reverse(f"character_build:{name}", args=(club.slug, character.pk, *args))


@pytest.fixture
def made(club, hero):
    owner = Membership.objects.get(pk=hero.owner_id)
    asi = factories.asi_feat(club)
    choices.record_pick(
        hero,
        hero.slot_feature,
        0,
        asi,
        "",
        owner,
        parts={"e1": ["strength", "strength"]},
    )
    return CharacterChoice.objects.get()


@pytest.mark.django_db
@pytest.mark.story(UNDO)
def test_owner_may_undo_inside_the_window_only(club, hero, player, made):
    assert undo.can_undo(player, hero, made)
    CharacterChoice.objects.update(chosen_at=timezone.now() - undo.UNDO_WINDOW)
    made.refresh_from_db()
    assert not undo.can_undo(player, hero, made)
    made.chosen_at = timezone.now() - undo.UNDO_WINDOW + timedelta(minutes=1)
    assert undo.can_undo(player, hero, made)


@pytest.mark.django_db
@pytest.mark.story(UNDO)
def test_owner_may_not_undo_a_pick_someone_else_made(club, hero, player, game_master, made):
    made.chosen_by = Membership.objects.get(user=game_master, club=club)
    assert not undo.can_undo(player, hero, made)
    assert not undo.can_undo(player, hero, None)


@pytest.mark.django_db
@pytest.mark.story(UNDO)
def test_staff_may_undo_at_any_time(club, hero, game_master, club_admin, made):
    made.chosen_at = timezone.now() - timedelta(days=90)
    assert undo.can_undo(game_master, hero, made)
    assert undo.can_undo(club_admin, hero, made)


@pytest.mark.django_db
@pytest.mark.story(UNDO)
def test_other_players_may_not_undo(club, hero, other_player, made):
    assert not undo.can_undo(other_player, hero, made)


@pytest.mark.django_db
@pytest.mark.story(UNDO)
def test_owner_posts_undo_and_the_slot_opens_again(club, hero, player, login, made):
    client = login(player)
    page = client.get(_url("choices", club, hero)).content.decode()
    assert "Undo" in page and "Strength +2" in page
    resp = client.post(
        _url("choice_clear", club, hero, hero.slot_feature.pk, 0), {"back": "choices"}
    )
    assert resp.status_code == 302
    assert resp.url == _url("choices", club, hero)
    assert not CharacterChoice.objects.exists()
    cleared = CharacterChoiceChange.objects.get(action="cleared")
    assert cleared.old_value == "Ability Score Improvement: Strength +2"
    assert "Choose a feat" in client.get(_url("choices", club, hero)).content.decode()


@pytest.mark.django_db
@pytest.mark.story(UNDO)
def test_undo_after_the_window_is_refused_for_the_owner(club, hero, player, login, made):
    CharacterChoice.objects.update(chosen_at=timezone.now() - timedelta(hours=25))
    client = login(player)
    page = client.get(_url("choices", club, hero)).content.decode()
    assert "Undo Boost" not in page and "choice_clear" not in page and "/clear/" not in page
    resp = client.post(_url("choice_clear", club, hero, hero.slot_feature.pk, 0), {})
    assert resp.status_code == 403
    assert CharacterChoice.objects.exists()


@pytest.mark.django_db
@pytest.mark.story(UNDO)
def test_history_page_shows_undo_to_the_owner_inside_the_window(club, hero, player, login, made):
    client = login(player)
    body = client.get(_url("choices_history", club, hero)).content.decode()
    assert "Undo Feat slot slot 1" in body
    resp = client.post(_url("choice_clear", club, hero, hero.slot_feature.pk, 0), {})
    assert resp.url == _url("choices_history", club, hero)
    assert not CharacterChoice.objects.exists()


@pytest.mark.django_db
@pytest.mark.story(UNDO)
def test_back_accepts_only_the_literal_choices(club, hero, player, login, made):
    resp = login(player).post(
        _url("choice_clear", club, hero, hero.slot_feature.pk, 0), {"back": "https://evil.test/"}
    )
    assert resp.url == _url("choices_history", club, hero)
