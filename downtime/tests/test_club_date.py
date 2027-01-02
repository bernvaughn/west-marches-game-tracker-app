from datetime import UTC, date, datetime
from unittest.mock import patch

import pytest
from django.urls import reverse

from downtime import saving, services
from downtime.models import DowntimeAction, DowntimeEntry, DowntimePointEntry

pytestmark = pytest.mark.story("U2509")


@pytest.mark.parametrize(
    "zone, moment, today",
    [
        ("America/New_York", datetime(2027, 1, 2, 1, tzinfo=UTC), date(2027, 1, 1)),
        ("America/New_York", datetime(2027, 1, 2, 5, 1, tzinfo=UTC), date(2027, 1, 2)),
        ("Asia/Tokyo", datetime(2027, 1, 1, 23, tzinfo=UTC), date(2027, 1, 2)),
    ],
)
def test_action_and_points_use_club_date(
    club, character, player, login, make_adventure, zone, moment, today
):
    club.timezone = zone
    club.save(update_fields=["timezone"])
    ending = DowntimeAction.objects.create(club=club, name="Bake", end_date=date(2027, 1, 1))
    starting = DowntimeAction.objects.create(club=club, name="Fish", start_date=date(2027, 1, 2))
    for action in (ending, starting):
        DowntimeEntry.objects.create(action=action, label="Reward", weight=1)
    live, closed = (ending, starting) if today == ending.end_date else (starting, ending)
    with patch("django.utils.timezone.now", return_value=moment):
        client = login(player)
        detail = client.get(reverse("downtime:action", args=[club.slug, live.pk]))
        assert detail.status_code == 200
        assert detail.context["cards"][0]["is_live"]
        other = client.get(reverse("downtime:action", args=[club.slug, closed.pk]))
        if closed == ending:
            assert other.status_code == 404
        else:
            assert other.context["cards"][0]["status"] == "upcoming"
        play = client.get(reverse("downtime:play", args=[club.slug]))
        assert [card["action"] for card in play.context["cards"]] == [live]
        assert saving.can_save_for(character, live)
        assert not saving.can_save_for(character, closed)
        award = services.award([character], 5, by=player)
        assert award[0].date == today
        services.spend(character, live, player)
        adventure = DowntimeAction.objects.create(
            club=club, name="Explore", start_date=today, end_date=today
        )
        make_adventure(adventure, {"text": "Start"})
        services.start_run(character, adventure, player)
        dates = DowntimePointEntry.objects.filter(character=character).values_list(
            "date", flat=True
        )
        assert list(dates) == [today] * 3


def test_page_queries(
    club,
    login,
    player,
    character,
    action,
    entry,
    make_adventure,
    club_admin,
    django_assert_num_queries,
):
    adventure = DowntimeAction.objects.create(club=club, name="Explore")
    make_adventure(adventure, {"text": "Start"})

    def check_page(client, page, count, *args):
        url = reverse(f"downtime:{page}", args=[club.slug, *args])
        with django_assert_num_queries(count):
            assert client.get(url).status_code == 200

    client = login(player)
    check_page(client, "play", 37)
    check_page(client, "action", 25, action.pk)
    check_page(client, "adventure_start", 19, adventure.pk)
    admin = login(club_admin)
    check_page(admin, "actions", 28)
    check_page(admin, "agenda", 30)
