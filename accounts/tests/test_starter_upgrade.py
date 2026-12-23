"""Tests for seeding pending starter pieces when a club's plan goes up (U1053)."""

import pytest
from django.urls import reverse

from accounts import starter_content, transfers
from accounts.models import Club, User
from accounts.starter_content import seed_starter_content
from config import plans
from quests.models import Quest

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1053")]


@pytest.fixture(autouse=True)
def calls(monkeypatch):
    seen = []
    for mod, names in [
        (starter_content.downtime_starter, ["seed_odd_jobs", "seed_bricked_up_door"]),
        (starter_content.quests_starter, ["seed_torches_quest"]),
        (starter_content.map_starter, ["seed_starter_map"]),
        (starter_content.play_sessions_starter, ["seed_starter_rumour"]),
        (starter_content.goals_starter, ["seed_notice_board_goal"]),
    ]:
        for name in names:
            monkeypatch.setattr(mod, name, lambda club, n=name: seen.append(n) or n)
    return seen


def _user(email, plan):
    user = User.objects.create_user(email, password="pw", display_name="U")
    user.plan = plan
    user.save()
    return user


def _free_club():
    club = Club.objects.create(name="C", slug="c", owner=_user("free@example.com", plans.FREE))
    seed_starter_content(club)
    return club


def _statuses(club):
    return dict(club.starter_pieces.values_list("key", "status"))


def _set_plan(login, site_admin, owner, plan):
    r = login(site_admin).post(reverse("site_account_plan", args=[owner.pk]), {"plan": plan})
    assert r.status_code == 302


def test_plan_change_seeds_pending_once(login, site_admin, calls):
    club = _free_club()
    assert _statuses(club)["quest"] == "pending"
    _set_plan(login, site_admin, club.owner, "plus")
    assert set(_statuses(club).values()) == {"seeded"}
    assert {"seed_torches_quest", "seed_starter_map"} <= set(calls)
    n = len(calls)
    _set_plan(login, site_admin, club.owner, "plus")
    assert len(calls) == n


def test_plan_change_skips_piece_when_club_has_content(login, site_admin):
    club = _free_club()
    Quest.objects.create(club=club, name="Mine")
    _set_plan(login, site_admin, club.owner, "plus")
    statuses = _statuses(club)
    assert statuses["quest"] == "skipped"
    assert statuses["map"] == "seeded"


def test_transfer_to_plus_owner_seeds_pending():
    club = _free_club()
    receiver = _user("plus@example.com", plans.PLUS)
    t = transfers.offer(club, receiver.email, club.owner)
    transfers.accept(t, receiver)
    assert set(_statuses(club).values()) == {"seeded"}


def test_transfer_of_club_without_pieces_seeds_nothing(calls):
    club = Club.objects.create(name="Old", slug="old", owner=_user("o@example.com", plans.FREE))
    receiver = _user("plus@example.com", plans.PLUS)
    t = transfers.offer(club, receiver.email, club.owner)
    transfers.accept(t, receiver)
    assert not club.starter_pieces.exists()
    assert calls == []
