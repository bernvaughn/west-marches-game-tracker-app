"""The "Since you were last here" dashboard card (story U1010)."""

from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.dashboard_providers import get_provider
from accounts.models import Membership
from downtime.models import DowntimePointEntry
from ledger.services import Line, record
from quests.models import Quest


def _visit(club, player, days_ago):
    membership = Membership.objects.get(user=player, club=club)
    membership.seen_before_today = (
        None if days_ago is None else timezone.now() - timedelta(days=days_ago)
    )
    membership.last_seen = None if days_ago is None else timezone.now()
    membership.save(update_fields=["seen_before_today", "last_seen"])


def _get(club, player, login):
    return login(player).get(reverse("accounts:player_dashboard", args=[club.slug]))


def _points(character, delta=3):
    DowntimePointEntry.objects.create(
        character=character, delta=delta, kind=DowntimePointEntry.Kind.AWARD
    )


def _old(days):
    return patch("django.utils.timezone.now", return_value=timezone.now() - timedelta(days=days))


@pytest.fixture
def old_quest(quest):
    quest.start_date = timezone.localdate() - timedelta(days=30)
    quest.save(update_fields=["start_date"])
    return quest


@pytest.mark.django_db
@pytest.mark.story("U1010")
def test_card_shows_each_line_with_links(club, player, character, item, login, old_quest):
    _visit(club, player, 3)
    _points(character, 4)
    record(character, "award", [Line(item=item, quantity=2), Line(coins=250)], note="loot")
    Quest.objects.filter(pk=old_quest.pk).update(start_date=timezone.localdate())
    html = _get(club, player, login).content.decode()
    assert 'id="dashboard-card-since"' in html
    assert "+4 downtime points earned" in html
    assert "2 x Rope" in html
    assert "received" in html
    assert reverse("downtime:play", kwargs={"club_slug": club.slug}) in html
    assert reverse("ledger:character_history", args=[club.slug, character.pk]) in html
    assert old_quest.name in html
    assert reverse("quests:detail", kwargs={"club_slug": club.slug, "pk": old_quest.pk}) in html


@pytest.mark.django_db
@pytest.mark.story("U1010")
@pytest.mark.parametrize("days_ago", [2, None])
def test_no_card_when_away_under_three_days_or_first_visit(
    club, player, character, login, old_quest, days_ago
):
    _visit(club, player, days_ago)
    _points(character)
    assert 'id="dashboard-card-since"' not in _get(club, player, login).content.decode()


@pytest.mark.django_db
@pytest.mark.story("U1010")
def test_no_card_when_nothing_new(club, player, character, login, old_quest):
    _visit(club, player, 5)
    assert 'id="dashboard-card-since"' not in _get(club, player, login).content.decode()


@pytest.mark.django_db
@pytest.mark.story("U1010")
def test_old_negative_and_purchase_entries_are_not_counted(
    club, player, character, item, login, old_quest
):
    with _old(10):
        _points(character, 9)
        record(character, "award", [Line(coins=500)], note="old")
    _points(character, -2)
    record(character, "purchase", [Line(item=item, quantity=1), Line(coins=-100)], note="buy")
    _visit(club, player, 5)
    assert 'id="dashboard-card-since"' not in _get(club, player, login).content.decode()


@pytest.mark.django_db
@pytest.mark.story("U1010")
def test_more_than_five_opened_things_link_to_the_town(club, player, character, login, old_quest):
    _visit(club, player, 5)
    for n in range(6):
        Quest.objects.filter(pk=old_quest.pk).update(start_date=timezone.localdate())
        clone = Quest.objects.get(pk=old_quest.pk)
        clone.pk = None
        clone.name = f"Fresh quest {n}"
        clone.save()
    html = _get(club, player, login).content.decode()
    assert "And 2 more" in html
    assert reverse("shops:index", kwargs={"club_slug": club.slug}) in html


@pytest.mark.django_db
@pytest.mark.story("U1010")
def test_should_show_runs_no_query_under_three_days(
    club, player, character, django_assert_num_queries
):
    _visit(club, player, 1)
    membership = Membership.objects.get(user=player, club=club)
    request = SimpleNamespace(club=club, user=player)
    with django_assert_num_queries(0):
        assert not get_provider("since").should_show(request, club, character, membership)
