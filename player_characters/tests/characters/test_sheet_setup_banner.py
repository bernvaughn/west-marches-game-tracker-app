"""Tests for the setup banner on the character sheet (story U812)."""

import pytest
from django.urls import reverse
from django.utils import timezone

pytestmark = [pytest.mark.django_db, pytest.mark.story("U812")]


def _html(login, user, club, character):
    url = reverse("characters:detail", kwargs={"club_slug": club.slug, "pk": character.pk})
    response = login(user).get(url)
    assert response.status_code == 200
    return response.content.decode()


@pytest.fixture
def in_setup(character):
    character.setup_open = True
    character.save(update_fields=["setup_open"])
    return character


def test_owner_sees_the_banner_with_both_links(club, login, player, in_setup):
    html = _html(login, player, club, in_setup)
    kw = {"club_slug": club.slug, "pk": in_setup.pk}
    assert "Setting up: step" in html
    assert f'href="{reverse("characters:setup_next", kwargs=kw)}"' in html
    assert f'href="{reverse("characters:setup", kwargs=kw)}"' in html
    assert "Continue" in html
    assert "All steps" in html


@pytest.mark.parametrize("who", ["game_master", "club_admin", "other_player"])
def test_other_viewers_do_not_see_it(club, login, in_setup, request, who):
    html = _html(login, request.getfixturevalue(who), club, in_setup)
    assert "Setting up:" not in html


def test_no_banner_when_setup_is_closed(club, login, player, character):
    assert "Setting up:" not in _html(login, player, club, character)


def test_no_banner_for_a_dead_character(club, login, player, in_setup):
    in_setup.died_on = timezone.localdate()
    in_setup.save(update_fields=["died_on"])
    assert "Setting up:" not in _html(login, player, club, in_setup)
