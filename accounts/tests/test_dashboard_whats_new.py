"""New and Ending badges on the dashboard ready list (story U1009)."""

from datetime import timedelta
from types import SimpleNamespace

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from accounts.dashboard_providers import get_provider
from accounts.models import Membership
from core.whats_new import local_day
from quests.models import Quest


def _visit(club, player, days_ago):
    membership = Membership.objects.get(user=player, club=club)
    when = timezone.now() - timedelta(days=days_ago)
    membership.seen_before_today = when
    membership.last_seen = timezone.now()
    membership.save(update_fields=["seen_before_today", "last_seen"])


def _context(club, player, character):
    request = SimpleNamespace(club=club, user=player)
    membership = Membership.objects.get(user=player, club=club)
    return get_provider("ready").get_context(request, club, character, membership)


def _row(ctx, key):
    return next((r for r in ctx["rows"] if r["key"] == key), None)


def _today(club):
    return local_day(club, timezone.now())


@pytest.fixture
def ready(club, player, character, item, give, quest):
    give(character, item, 2)
    return quest


@pytest.mark.django_db
@pytest.mark.story("U1009")
def test_new_quest_shows_new_badge(club, player, character, ready):
    _visit(club, player, 10)
    badge = _row(_context(club, player, character), "quests")["whats_new_badge"]
    assert badge.kind == "new"


@pytest.mark.django_db
@pytest.mark.story("U1009")
def test_ending_beats_new(club, player, character, ready):
    _visit(club, player, 10)
    ready.end_date = _today(club) + timedelta(days=2)
    ready.save(update_fields=["end_date"])
    badge = _row(_context(club, player, character), "quests")["whats_new_badge"]
    assert badge.label == "Ends in 2 days"


@pytest.mark.django_db
@pytest.mark.story("U1009")
def test_soonest_ending_wins(club, player, character, item, give, ready):
    _visit(club, player, 3)
    ready.end_date = _today(club) + timedelta(days=5)
    ready.save(update_fields=["end_date"])
    other = Quest.objects.get(pk=ready.pk)
    other.pk = None
    other.name = "Second"
    other.end_date = _today(club) + timedelta(days=1)
    other.save()
    for req in ready.requirements.all():
        req.pk = None
        req.quest = other
        req.save()
    badge = _row(_context(club, player, character), "quests")["whats_new_badge"]
    assert badge.label == "Ends tomorrow"


@pytest.mark.django_db
@pytest.mark.story("U1009")
def test_old_quest_has_no_badge_and_downtime_never_does(club, player, character, ready):
    _visit(club, player, 3)
    ctx = _context(club, player, character)
    assert _row(ctx, "quests")["whats_new_badge"] is None
    assert all(r.get("whats_new_badge") is None for r in ctx["rows"] if r["key"] != "quests")


@pytest.mark.django_db
@pytest.mark.story("U1009")
def test_badge_renders_with_status_prefix(rf, club, player, character, ready):
    _visit(club, player, 10)
    ctx = _context(club, player, character)
    from django.template.loader import render_to_string

    out = render_to_string(
        "accounts/_dashboard_ready.html",
        {"provider_context": ctx, "club": club},
        request=rf.get("/"),
    )
    assert 'data-whats-new="new"' in out
    assert "Status: " in out


@pytest.mark.django_db
@pytest.mark.story("U1009")
def test_badge_adds_no_query(club, player, character, ready):
    _visit(club, player, 10)
    with CaptureQueriesContext(connection) as new_q:
        assert _row(_context(club, player, character), "quests")["whats_new_badge"]
    _visit(club, player, 3)
    with CaptureQueriesContext(connection) as old_q:
        assert _row(_context(club, player, character), "quests")["whats_new_badge"] is None
    assert len(new_q) == len(old_q)
