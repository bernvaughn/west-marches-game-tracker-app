"""One look: goal pages use the shared back link and empty panel."""

import pytest
from django.urls import reverse

pytestmark = [pytest.mark.django_db, pytest.mark.story("U639")]


def _get(user, login, name, *args):
    return login(user).get(reverse(name, args=args)).content.decode()


def test_new_goal_form_back_link(club, game_master, login):
    html = _get(game_master, login, "goals:create", club.slug)
    assert "wm-back-link" in html
    assert "Back to club goals" in html


def test_edit_and_close_back_to_goal(club, game_master, login, make_goal):
    goal = make_goal(club, "Rebuild the bridge", points=2)
    for name in ("goals:edit", "goals:close"):
        html = _get(game_master, login, name, club.slug, goal.pk)
        assert "wm-back-link" in html
        assert "Back to Rebuild the bridge" in html


def test_detail_back_link_replaces_breadcrumbs(club, player, login, make_goal):
    goal = make_goal(club, "Rebuild the bridge", points=2)
    html = _get(player, login, "goals:detail", club.slug, goal.pk)
    assert "Back to club goals" in html
    assert "wm-breadcrumbs" not in html
    assert html.count("<h1") == 1


@pytest.mark.story("U660")
def test_detail_empty_helpers_panel(club, player, login, make_goal):
    goal = make_goal(club, "Rebuild the bridge", points=2)
    html = _get(player, login, "goals:detail", club.slug, goal.pk)
    assert "wm-empty--compact" in html
    assert "Nobody has given yet." in html
