"""Tests for starter content seeding (U1053)."""

import pytest
from django.urls import reverse

from accounts import starter_content
from accounts.models import Club, StarterPiece, User
from accounts.starter_content import seed_pending_starters, seed_starter_content
from config import plans
from downtime.models import AdventurePrompt, DowntimeAction
from quests.models import Quest

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1053")]

ALL = {"downtime", "adventure", "quest", "map", "rumour", "goal"}
GATED = {"adventure", "quest", "map"}


@pytest.fixture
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


def _owned(plan):
    owner = User.objects.create_user(f"{plan}@example.com", password="pw", display_name="O")
    owner.plan = plan
    owner.save()
    return Club.objects.create(name="C", slug=f"c-{plan}", owner=owner)


def _statuses(club):
    return dict(club.starter_pieces.values_list("key", "status"))


def test_free_owner_gets_pending_gated_pieces(calls):
    club = _owned(plans.FREE)
    result = seed_starter_content(club)
    assert set(result) == ALL
    assert _statuses(club) == {k: ("pending" if k in GATED else "seeded") for k in ALL}
    assert sorted(calls) == ["seed_notice_board_goal", "seed_odd_jobs", "seed_starter_rumour"]


def test_plus_owner_and_ownerless_get_all_seeded(calls):
    for club in (_owned(plans.PLUS), Club.objects.create(name="N", slug="n")):
        seed_starter_content(club)
        assert set(_statuses(club).values()) == {"seeded"}
        assert set(_statuses(club)) == ALL


def test_seed_starter_content_is_idempotent(calls):
    club = _owned(plans.PLUS)
    seed_starter_content(club)
    n = len(calls)
    assert seed_starter_content(club) == {}
    assert len(calls) == n


def test_second_club_does_not_change_first(calls):
    first = _owned(plans.FREE)
    seed_starter_content(first)
    before = _statuses(first)
    seed_starter_content(Club.objects.create(name="N", slug="n"))
    assert _statuses(first) == before


def test_pending_seeded_once_after_upgrade(calls):
    club = _owned(plans.FREE)
    seed_starter_content(club)
    assert seed_pending_starters(club) == []
    club.owner.plan = plans.PLUS
    club.owner.save()
    club = Club.objects.get(pk=club.pk)
    assert set(seed_pending_starters(club)) == GATED
    assert set(_statuses(club).values()) == {"seeded"}
    assert seed_pending_starters(club) == []


def test_pending_skipped_when_club_has_content(calls):
    club = _owned(plans.FREE)
    seed_starter_content(club)
    Quest.objects.create(club=club, name="Mine")
    action = DowntimeAction.objects.create(club=club, name="A")
    AdventurePrompt.objects.create(action=action, text="x", is_root=True)
    club.owner.plan = plans.PLUS
    club.owner.save()
    club = Club.objects.get(pk=club.pk)
    assert set(seed_pending_starters(club)) == {"map"}
    statuses = _statuses(club)
    assert statuses["quest"] == "skipped"
    assert statuses["adventure"] == "skipped"
    assert statuses["map"] == "seeded"
    assert seed_pending_starters(club) == []


def test_existing_club_gets_nothing(calls):
    club = Club.objects.create(name="Old", slug="old")
    assert seed_pending_starters(club) == []
    assert not StarterPiece.objects.exists()


def test_new_club_view_seeds_for_free_owner(site_admin, login, calls):
    r = login(site_admin).post(
        reverse("site_club_new"),
        {
            "name": "Club C",
            "slug": "",
            "admin_email": "boss@example.com",
            "admin_display_name": "Boss",
            "timezone": "UTC",
        },
    )
    assert r.status_code == 200
    club = Club.objects.get(slug="club-c")
    assert club.owner.plan == plans.FREE
    assert _statuses(club) == {k: ("pending" if k in GATED else "seeded") for k in ALL}
