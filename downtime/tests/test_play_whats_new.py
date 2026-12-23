from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from core.whats_new import local_day
from downtime.models import DowntimeAction, DowntimeEntry
from tests.test_query_budgets import measure

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1008")]


def _today(club):
    return local_day(club, timezone.now())


def _visited(club, user):
    now = timezone.now()
    Membership.objects.filter(club=club, user=user).update(
        last_seen=now, seen_before_today=now - timedelta(days=3)
    )


def _page(client, club, query=""):
    return client.get(reverse("downtime:play", args=[club.slug]) + query).content.decode()


def _make(club, name, **kw):
    action = DowntimeAction.objects.create(club=club, name=name, **kw)
    DowntimeEntry.objects.create(action=action, label="Bread", weight=1, coins=10)
    return action


def test_new_action_shows_new(club, player, login):
    _make(club, "Fresh", start_date=_today(club) - timedelta(days=1))
    _visited(club, player)
    assert 'data-whats-new="new"' in _page(login(player), club)


def test_ending_action_shows_days(club, player, login):
    _make(
        club,
        "Closing",
        start_date=_today(club) - timedelta(days=1),
        end_date=_today(club) + timedelta(days=2),
    )
    _visited(club, player)
    body = _page(login(player), club)
    assert "Ends in 2 days" in body
    assert 'data-whats-new="new"' not in body


def test_old_open_action_has_no_badge(club, player, login):
    _make(club, "Old", start_date=_today(club) - timedelta(days=30))
    _visited(club, player)
    assert "data-whats-new" not in _page(login(player), club)


def test_no_earlier_visit_shows_no_new(club, player, login):
    _make(club, "Fresh", start_date=_today(club) - timedelta(days=1))
    assert 'data-whats-new="new"' not in _page(login(player), club)


def test_upcoming_action_has_no_badge(club, player, login):
    _make(club, "Soon", start_date=_today(club) + timedelta(days=2))
    _visited(club, player)
    body = _page(login(player), club, "?availability=upcoming")
    assert "Soon" in body
    assert "data-whats-new" not in body


def test_badges_add_no_query(club, player, login):
    for n in range(3):
        _make(club, f"Job {n}", start_date=_today(club) - timedelta(days=40))
    client = login(player)
    url = reverse("downtime:play", args=[club.slug])
    plain, _ = measure(client, url)
    DowntimeAction.objects.update(
        start_date=_today(club) - timedelta(days=1), end_date=_today(club) + timedelta(days=2)
    )
    _visited(club, player)
    with_badges, _ = measure(client, url)
    assert "Ends in 2 days" in client.get(url).content.decode()
    assert with_badges == plain
