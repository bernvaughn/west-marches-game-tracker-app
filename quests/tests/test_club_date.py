from datetime import UTC, date, datetime
from unittest.mock import patch

import pytest
from django.urls import reverse

from quests.tests.conftest import _make


@pytest.mark.story("U2498")
@pytest.mark.parametrize(
    "zone, moment, expected",
    [
        ("America/New_York", datetime(2027, 1, 2, 1, tzinfo=UTC), "Last day"),
        ("America/New_York", datetime(2027, 1, 2, 5, 1, tzinfo=UTC), "First day"),
        ("Asia/Tokyo", datetime(2027, 1, 1, 23, tzinfo=UTC), "First day"),
    ],
)
def test_board_and_detail_use_club_date(club, player, item, login, zone, moment, expected):
    club.timezone = zone
    club.save(update_fields=["timezone"])
    ending = _make(club, "Last day", item, end_date=date(2027, 1, 1))
    starting = _make(club, "First day", item, start_date=date(2027, 1, 2))
    with patch("django.utils.timezone.now", return_value=moment):
        client = login(player)
        board = client.get(reverse("quests:index", args=[club.slug]))
        assert [q.name for q in board.context["board"]] == [expected]
        for quest in (ending, starting):
            detail = client.get(reverse("quests:detail", args=[club.slug, quest.pk]))
            assert detail.status_code == (200 if quest.name == expected else 404)


@pytest.mark.story("U2498")
def test_quest_queries(club, login, player, character, item, django_assert_num_queries):
    quest = _make(club, "Quest", item)
    client = login(player)
    with django_assert_num_queries(27):
        client.get(reverse("quests:index", args=[club.slug]))
    with django_assert_num_queries(20):
        client.get(reverse("quests:detail", args=[club.slug, quest.pk]))


@pytest.mark.story("U2498")
def test_same_instant_in_two_clubs(club, other_club, django_assert_num_queries):
    from play_sessions.core import club_day, club_today

    club.timezone = "America/New_York"
    other_club.timezone = "Asia/Tokyo"
    moment = datetime(2027, 1, 2, 1, tzinfo=UTC)
    with patch("django.utils.timezone.now", return_value=moment), django_assert_num_queries(0):
        assert club_today(club) == date(2027, 1, 1)
        assert club_today(other_club) == date(2027, 1, 2)
        assert club_day(club, moment) == date(2027, 1, 1)
        assert club_day(club, moment.date()) == moment.date()
        assert club_day(club, None) is None


@pytest.mark.story("U2498")
def test_evening_turn_in(club, character, player, item, give):
    from quests import services
    from quests.templatetags.quest_needs import quest_needs

    club.timezone = "America/New_York"
    last_day = date(2027, 1, 1)
    quest = _make(club, "Last day", item, end_date=last_day)
    _make(club, "Tomorrow", item, start_date=date(2027, 1, 2))
    give(character, item, 2)
    with patch("django.utils.timezone.now", return_value=datetime(2027, 1, 2, 1, tzinfo=UTC)):
        assert quest_needs(character) == {item.pk: [quest.name]}
        assert services.ready_quests(character) == [quest]
        completed, failed = services.turn_in_all(character, player)
        assert completed == [quest]
        assert not failed
        assert quest.completions.get().date == last_day
