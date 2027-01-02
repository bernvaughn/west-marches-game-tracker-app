"""Connector proposals at the boundaries of a club day."""

from datetime import UTC, date, datetime
from unittest.mock import patch

import pytest

from agent_access.change_kinds import (
    ChangeInvalid,
    downtime_action_create,
    downtime_action_retire,
    quest_create,
    quest_retire,
)
from agent_access.services.changes import approve, propose
from downtime.models import DowntimeAction
from quests.models import Quest


@pytest.fixture
def quest_payload(item):
    return {
        "name": "Gather herbs",
        "requirements": [{"item_id": item.pk, "quantity": 1}],
        "rewards": [{"coins": 100}],
    }


@pytest.fixture(
    params=[
        ("America/New_York", datetime(2027, 1, 2, 1, tzinfo=UTC), date(2027, 1, 1)),
        ("America/New_York", datetime(2027, 1, 2, 5, 1, tzinfo=UTC), date(2027, 1, 2)),
        ("Asia/Tokyo", datetime(2027, 1, 1, 23, tzinfo=UTC), date(2027, 1, 2)),
    ],
    ids=["new-york-evening", "new-york-after-midnight", "tokyo-morning"],
)
def club_date(request, club):
    club.timezone, moment, today = request.param
    club.save(update_fields=["timezone"])
    with patch("django.utils.timezone.now", return_value=moment):
        yield today


@pytest.mark.story("A32")
@pytest.mark.story("A17")
@pytest.mark.parametrize(
    "model, retire",
    [(Quest, quest_retire), (DowntimeAction, downtime_action_retire)],
)
def test_retire_defaults_to_club_date(club, club_date, model, retire, django_assert_num_queries):
    model.objects.create(club=club, name="Gather herbs")
    with django_assert_num_queries(1):
        proposal = retire.validate(club, {"name": "Gather herbs"})
    assert proposal["end_date"] == club_date.isoformat()


@pytest.mark.story("A32")
@pytest.mark.story("A16")
def test_name_stays_taken_through_last_club_day(club, club_date, quest_payload):
    last_day = date(2027, 1, 1)
    Quest.objects.create(club=club, name="Gather herbs", end_date=last_day)
    DowntimeAction.objects.create(club=club, name="Gather herbs", end_date=last_day)
    action = {"name": "Gather herbs"}
    if club_date == last_day:
        with pytest.raises(ChangeInvalid, match="already exists"):
            quest_create.validate(club, quest_payload)
        with pytest.raises(ChangeInvalid, match="already exists"):
            downtime_action_create.validate(club, action)
    else:
        quest_create.validate(club, quest_payload)
        downtime_action_create.validate(club, action)


@pytest.mark.story("A32")
@pytest.mark.parametrize("kind", ["quest_create", "quest_update"])
def test_approval_announces_quest_when_live_in_club(
    club, club_date, gm_connection, club_admin, quest_payload, kind
):
    connection, _ = gm_connection
    payload = {"name": quest_payload["name"], "start_date": "2027-01-02"}
    if kind == "quest_create":
        payload.update(quest_payload)
    else:
        Quest.objects.create(club=club, name=payload["name"], start_date=date(2027, 1, 3))
    change, _ = propose(connection, kind, payload)
    with patch("quests.notices.notify_new_quest") as notify:
        approve(change, club_admin)
    if club_date >= date(2027, 1, 2):
        notify.assert_called_once()
    else:
        notify.assert_not_called()
