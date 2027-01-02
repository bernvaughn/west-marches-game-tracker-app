from datetime import UTC, date, datetime, timedelta
from unittest.mock import patch

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts import invites
from accounts.models import Membership, Message
from accounts.tests.test_club_export_views import ready
from quests.models import Quest
from shops.models import Rotation, Shop

pytestmark = pytest.mark.story("U2501")


@pytest.fixture(
    params=[
        ("America/New_York", datetime(2027, 1, 2, 1, tzinfo=UTC), date(2027, 1, 1)),
        ("America/New_York", datetime(2027, 1, 2, 5, 1, tzinfo=UTC), date(2027, 1, 2)),
        ("Asia/Tokyo", datetime(2027, 1, 1, 23, tzinfo=UTC), date(2027, 1, 2)),
    ]
)
def today(request, club):
    club.timezone, moment, expected = request.param
    club.save(update_fields=["timezone"])
    with patch("django.utils.timezone.now", return_value=moment):
        yield expected


@pytest.fixture
def live_quest(club, today):
    last = Quest.objects.create(club=club, name="Day one", end_date=date(2027, 1, 1))
    first = Quest.objects.create(club=club, name="Day two", start_date=date(2027, 1, 2))
    return last if today.day == 1 else first


def test_search(club, player, login, live_quest, today, django_assert_num_queries):
    for day in (1, 2):
        when = date(2027, 1, day)
        rotation = Rotation.objects.create(
            club=club, name=f"Day {day}", open_date=when, close_date=when
        )
        rotation.shops.add(Shop.objects.create(club=club, name=f"Day shop {day}"))
    client = login(player)
    with django_assert_num_queries(10):
        response = client.get(reverse("accounts:search", args=[club.slug]), {"q": "Day"})
    assert {row["label"] for row in response.json()["results"]} == {
        live_quest.name,
        f"Day shop {today.day}",
    }


def test_poster(club, club_admin, club_admin_client, live_quest, django_assert_num_queries):
    link = invites.create_link(club, created_by=club_admin, label="Flyer")
    with django_assert_num_queries(46):
        response = club_admin_client.get(reverse("invites:link_poster", args=[club.slug, link.pk]))
    choices = response.context["form"].fields["quests"].choices
    assert (str(live_quest.pk), live_quest.name) in choices
    assert live_quest.name in [cell.example for cell in response.context["sheet"].cells]


def test_grant(club, club_admin_client, player, character, today, django_assert_num_queries):
    msg = Message.objects.create(
        club=club,
        sender=Membership.objects.get(user=player, club=club),
        character=character,
        body="Coins",
    )
    with django_assert_num_queries(33):
        response = club_admin_client.get(
            reverse("accounts:message_give_coins", args=[club.slug, msg.pk])
        )
    assert response.context["form"]["date"].value() == today


def test_downloads(club, club_admin, club_admin_client, today, django_assert_num_queries):
    club.owner = club_admin
    club.save(update_fields=["owner"])
    export = ready(club)
    # The ZIP keeps its completion date when the owner downloads it a day later.
    with patch("django.utils.timezone.now", return_value=timezone.now() + timedelta(days=1)):
        with django_assert_num_queries(8):
            archive = club_admin_client.get(
                reverse("accounts:club_export_download", args=[club.slug, export.pk])
            )
    with django_assert_num_queries(9):
        csv = club_admin_client.get(reverse("characters:export_csv", args=[club.slug]))
    assert f"-export-{today}.zip" in archive["Content-Disposition"]
    assert f"-{today}.csv" in csv["Content-Disposition"]
