"""Tests for goals admin FK widgets."""

import pytest
from django.core.checks import run_checks
from django.urls import reverse

from goals.models import GoalItemNeed, GoalReward
from quests.models import Quest

pytestmark = [pytest.mark.django_db, pytest.mark.story("U2399")]


def _get(client, name, *args):
    response = client.get(reverse(name, args=args))
    assert response.status_code == 200
    return response.content.decode()


def test_club_goal_admin_widgets(site_admin, login, club, item, make_goal):
    client = login(site_admin)
    goal = make_goal(club, items={item: 2})
    _get(client, "admin:goals_clubgoal_changelist")
    html = _get(client, "admin:goals_clubgoal_change", goal.pk)
    assert "admin-autocomplete" in html
    for field_id in ("id_club", "id_created_by", "id_item_needs-0-item"):
        assert f'id="{field_id}"' in html


def test_goal_item_need_admin_widgets(site_admin, login, club, item, make_goal):
    client = login(site_admin)
    goal = make_goal(club, items={item: 2})
    need = GoalItemNeed.objects.get(goal=goal)
    _get(client, "admin:goals_goalitemneed_changelist")
    html = _get(client, "admin:goals_goalitemneed_change", need.pk)
    assert "admin-autocomplete" in html
    assert 'id="id_goal"' in html
    assert 'id="id_item"' in html


def test_goal_reward_admin_widgets(site_admin, login, club, make_goal):
    client = login(site_admin)
    goal = make_goal(club)
    quest = Quest.objects.create(club=club, name="Reward quest")
    reward = GoalReward.objects.create(goal=goal, kind="quest", quest=quest)
    _get(client, "admin:goals_goalreward_changelist")
    html = _get(client, "admin:goals_goalreward_change", reward.pk)
    assert "admin-autocomplete" in html
    for name in (
        "goal",
        "shop",
        "quest",
        "downtime_action",
        "location",
        "planned_by",
        "opened_by",
    ):
        assert f'id="id_{name}"' in html


def test_admin_checks_clean():
    assert [e for e in run_checks() if e.id.startswith("admin.")] == []
