from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from core.whats_new import local_day
from quests.models import Quest, QuestCompletion
from tests.test_query_budgets import measure

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1008")]


def _today(club):
    return local_day(club, timezone.now())


def _visited(club, user):
    now = timezone.now()
    Membership.objects.filter(club=club, user=user).update(
        last_seen=now, seen_before_today=now - timedelta(days=3)
    )


def _board(client, club):
    return client.get(reverse("quests:index", args=[club.slug])).content.decode()


def _set(quest, **fields):
    Quest.objects.filter(pk=quest.pk).update(**fields)


def test_new_quest_shows_new(club, player, login, quest):
    _set(quest, start_date=_today(club) - timedelta(days=1))
    _visited(club, player)
    assert 'data-whats-new="new"' in _board(login(player), club)


def test_ending_quest_shows_days_not_new(club, player, login, quest):
    _set(
        quest,
        start_date=_today(club) - timedelta(days=1),
        end_date=_today(club) + timedelta(days=2),
    )
    _visited(club, player)
    body = _board(login(player), club)
    assert "Ends in 2 days" in body
    assert 'data-whats-new="new"' not in body


def test_old_quest_has_no_badge(club, player, login, quest):
    _set(quest, start_date=_today(club) - timedelta(days=30))
    _visited(club, player)
    assert "data-whats-new" not in _board(login(player), club)


def test_no_earlier_visit_shows_no_new(club, player, login, quest):
    _set(quest, start_date=_today(club) - timedelta(days=1))
    assert 'data-whats-new="new"' not in _board(login(player), club)


def test_taken_down_quest_has_no_badge(club, player, login, quest):
    _set(
        quest,
        start_date=_today(club) - timedelta(days=5),
        end_date=_today(club) - timedelta(days=1),
    )
    _visited(club, player)
    body = _board(login(player), club)
    assert quest.name in body
    assert "data-whats-new" not in body


def test_badges_add_no_query(club, player, login, quest):
    _set(quest, start_date=_today(club) - timedelta(days=40))
    client = login(player)
    url = reverse("quests:index", args=[club.slug])
    plain, _ = measure(client, url)
    _set(
        quest,
        start_date=_today(club) - timedelta(days=1),
        end_date=_today(club) + timedelta(days=2),
    )
    _visited(club, player)
    with_badges, _ = measure(client, url)
    assert "Ends in 2 days" in _board(client, club)
    assert with_badges == plain


@pytest.mark.story("U1024")
def test_never_visited_member_sees_new_since_joining(club, player, login, quest):
    Membership.objects.filter(user=player, club=club).update(
        last_seen=None, seen_before_today=None, created=timezone.now() - timedelta(days=10)
    )
    _set(quest, start_date=_today(club) - timedelta(days=1))
    assert 'data-whats-new="new"' in _board(login(player), club)


@pytest.mark.story("U1024")
def test_completed_quest_has_no_new_but_keeps_ending(club, player, login, quest, character):
    _set(
        quest,
        start_date=_today(club) - timedelta(days=1),
        end_date=_today(club) + timedelta(days=2),
        max_per_character=1,
    )
    QuestCompletion.objects.create(quest=quest, character=character, date=_today(club))
    _visited(club, player)
    client = login(player)
    body = _board(client, club)
    assert 'data-whats-new="new"' not in body
    assert "Ends in 2 days" in body
    _set(quest, end_date=None)
    assert 'data-whats-new="new"' not in _board(client, club)
