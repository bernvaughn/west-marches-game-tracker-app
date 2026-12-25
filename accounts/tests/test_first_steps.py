from datetime import UTC, datetime

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.first_steps import STEPS, all_done, step_rows
from accounts.models import ClubInviteLink, JoinRequest, Membership, WhitelistEntry
from downtime.models import DowntimeAction
from goals.models import ClubGoal
from map.models import HexMap, Location
from play_sessions.models import PlaySession, Rumour
from quests.models import Quest

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1051")]


def done(club):
    return {r["key"]: r["done"] for r in step_rows(club)}


def test_fresh_club_nothing_done(club, club_admin):
    rows = step_rows(club)
    steps = [s for s in STEPS if s[0] != "starter"]
    assert [r["key"] for r in rows] == [s[0] for s in steps]
    assert [r["label"] for r in rows] == [s[1] for s in steps]
    assert rows[0]["url"] == "/c/club-a/accounts/settings/"
    assert not any(r["done"] for r in rows)
    assert not all_done(rows)


def test_settings_and_shop_columns(club, club_admin):
    club.settings_saved_at = timezone.now()
    club.shop_checked_at = timezone.now()
    d = done(club)
    assert d["settings"] and d["shop"] and not d["invite"]


def test_session_and_downtime(club, club_admin):
    PlaySession.objects.create(
        club=club, title="S", starts_at=datetime(2030, 1, 1, tzinfo=UTC), cancelled=True
    )
    DowntimeAction.objects.create(club=club, name="Work")
    d = done(club)
    assert d["session"] and d["downtime"]


def test_invite_link(club, club_admin):
    ClubInviteLink.objects.create(club=club, expires_at=timezone.now())
    assert done(club)["invite"]


def test_join_request(club, club_admin, other_player):
    Membership.objects.filter(user=other_player).delete()
    JoinRequest.objects.create(club=club, user=other_player)
    assert done(club)["invite"]


def test_whitelist_non_admin(club, club_admin):
    WhitelistEntry.objects.create(club=club, email="new@example.com")
    assert done(club)["invite"]


def test_whitelist_admin_email_alone_is_not_done(club, club_admin):
    WhitelistEntry.objects.create(club=club, email="ADMIN@example.com")
    assert not done(club)["invite"]


def test_second_member(club, club_admin, player):
    assert done(club)["invite"]


def test_deactivated_member_alone_is_not_done(club, club_admin, player):
    Membership.objects.filter(user=player).update(deactivated_at=timezone.now())
    assert not done(club)["invite"]


def test_all_done(club, club_admin, player):
    club.settings_saved_at = club.shop_checked_at = timezone.now()
    PlaySession.objects.create(club=club, title="S", starts_at=datetime(2030, 1, 1, tzinfo=UTC))
    DowntimeAction.objects.create(club=club, name="Work")
    assert all_done(step_rows(club))


def test_query_budget(club, club_admin, django_assert_max_num_queries):
    with django_assert_max_num_queries(7):
        step_rows(club)


@pytest.mark.story("U1410")
def test_starter_action_alone_is_done(club, club_admin):
    DowntimeAction.objects.create(club=club, name="Odd Jobs", is_starter=True)
    assert done(club)["downtime"]


@pytest.mark.story("U1410")
def test_downtime_step_label_and_link(club, club_admin):
    row = {r["key"]: r for r in step_rows(club)}["downtime"]
    assert row["label"] == "Check your downtime actions"
    assert row["url"] == reverse("downtime:actions", args=[club.slug])


@pytest.mark.story("U1421")
def test_starter_step_counts_the_general_store(club, club_admin):
    from accounts.starter_content import seed_starter_content
    from shops.models import Shop

    seed_starter_content(club)
    for model in (Rumour, DowntimeAction, ClubGoal, Quest, HexMap, Location):
        model.objects.update(is_starter=False)
    shop = Shop.objects.create(club=club, name="General Store", is_starter=True)
    assert done(club)["starter"] is False
    Shop.objects.filter(pk=shop.pk).update(is_starter=False)
    assert done(club)["starter"] is True
