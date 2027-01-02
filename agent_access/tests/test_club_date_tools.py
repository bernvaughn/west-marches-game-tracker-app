from datetime import UTC, date, datetime
from unittest.mock import patch

import pytest

from downtime.models import DowntimeAction
from quests.models import Quest
from shops.models import Rotation

pytestmark = [pytest.mark.story("U2508"), pytest.mark.django_db]

CASES = [
    ("America/New_York", datetime(2027, 1, 2, 1, tzinfo=UTC), "live", date(2027, 1, 1)),
    ("America/New_York", datetime(2027, 1, 2, 5, 1, tzinfo=UTC), "ended", date(2027, 1, 2)),
    ("Asia/Tokyo", datetime(2027, 1, 1, 23, tzinfo=UTC), "ended", date(2027, 1, 2)),
]


def sc(mcp, secret, tool, **args):
    status, result = mcp(secret, tool, **args)
    assert status == 200 and not result.get("isError"), result
    return result["structuredContent"]


@pytest.mark.parametrize("zone, moment, status, today", CASES)
def test_lookup_tools_use_club_date(club, gm_connection, mcp, zone, moment, status, today):
    club.timezone = zone
    club.save(update_fields=["timezone"])
    quest = Quest.objects.create(club=club, name="Q", end_date=date(2027, 1, 1))
    DowntimeAction.objects.create(club=club, name="D", cost=1, end_date=date(2027, 1, 1))
    Rotation.objects.create(club=club, name="R", open_date=date(2026, 12, 1), close_date=today)
    secret = gm_connection[1]
    with patch("django.utils.timezone.now", return_value=moment):
        quests = sc(mcp, secret, "list_quests", status="all")["quests"]
        assert [q["status"] for q in quests] == [status]
        assert sc(mcp, secret, "get_quest", quest_id=quest.pk)["status"] == status
        actions = sc(mcp, secret, "list_downtime_actions")["actions"]
        assert [a["status"] for a in actions] == [status]
        current = sc(mcp, secret, "list_rotations", only_current=True)["rotations"]
        assert len(current) == 1


def test_rotation_closing_yesterday_is_not_current(club, gm_connection, mcp):
    club.timezone = "Asia/Tokyo"
    club.save(update_fields=["timezone"])
    Rotation.objects.create(
        club=club, name="R", open_date=date(2026, 12, 1), close_date=date(2027, 1, 1)
    )
    moment = datetime(2027, 1, 1, 23, tzinfo=UTC)
    with patch("django.utils.timezone.now", return_value=moment):
        rows = sc(mcp, gm_connection[1], "list_rotations", only_current=True)["rotations"]
    assert rows == []


def test_list_rotations_queries_are_stable(club, gm_connection, mcp, django_assert_num_queries):
    Rotation.objects.create(club=club, name="R", open_date=date(2026, 12, 1))
    with django_assert_num_queries(9):
        sc(mcp, gm_connection[1], "list_rotations")
