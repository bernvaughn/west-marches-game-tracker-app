import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from accounts import approvals
from accounts.models import Club, Membership
from character_options.custom_values import pending_total
from core import request_memo

pytestmark = [pytest.mark.django_db, pytest.mark.story("U979")]


def _req(rf, user, club):
    request = rf.get("/")
    request.user = user
    request.club = club
    request.membership = Membership.objects.filter(user=user, club=club).first()
    return request


@pytest.fixture
def memo_on():
    token = request_memo._store.set({})
    try:
        yield
    finally:
        request_memo._store.reset(token)


@pytest.fixture
def spy(monkeypatch):
    calls = []

    def provider(request):
        calls.append(request.user.pk)
        return ("Spy", 2, "/spy/")

    monkeypatch.setattr(approvals, "_providers", [provider])
    monkeypatch.setattr(approvals, "_provider_features", {})
    return calls


@pytest.mark.sheet_lazy
def test_sheet_runs_providers_once(spy, club, game_master, character, login):
    url = reverse("characters:detail", args=[club.slug, character.pk])
    response = login(game_master).get(url)
    assert response.status_code == 200
    assert spy == [game_master.pk]


def test_no_memo_runs_every_call(spy, rf, club, game_master):
    request = _req(rf, game_master, club)
    approvals.pending_approvals(request)
    approvals.pending_approvals(request)
    assert len(spy) == 2


def test_memo_stores_once_and_returns_copies(spy, memo_on, rf, club, game_master):
    request = _req(rf, game_master, club)
    first = approvals.pending_approvals(request)
    first.clear()
    second = approvals.pending_approvals(request)
    assert len(spy) == 1
    assert [a.count for a in second] == [2]


def test_keys_keep_users_apart(spy, memo_on, rf, club, game_master, player):
    approvals.pending_approvals(_req(rf, game_master, club))
    approvals.pending_approvals(_req(rf, player, club))
    assert sorted(spy) == sorted([game_master.pk, player.pk])


def test_pending_total_keeps_clubs_apart(memo_on, club, django_assert_num_queries):
    other = Club.objects.create(name="Club B", slug="club-b")
    pending_total(club)
    with django_assert_num_queries(0):
        pending_total(club)
    with CaptureQueriesContext(connection) as ctx:
        pending_total(other)
    assert len(ctx) > 0


def test_model_write_clears_memo(spy, memo_on, rf, club, game_master):
    request = _req(rf, game_master, club)
    approvals.pending_approvals(request)
    Club.objects.create(name="Club C", slug="club-c")
    approvals.pending_approvals(request)
    assert len(spy) == 2
