from datetime import UTC, datetime, timedelta

import pytest
from django.utils.formats import date_format

from accounts.features import set_feature
from downtime import held_points
from downtime.models import ClearedHeldPoints, DowntimePointEntry
from play_sessions.models import PlaySession, SessionAward, SessionRsvpAward
from quests.models import Quest, QuestCompletion

pytestmark = [
    pytest.mark.django_db,
    pytest.mark.story("U234"),
    pytest.mark.story("U235"),
    pytest.mark.story("U784"),
]


def quest_hold(club, character):
    quest = Quest.objects.create(club=club, name="The tower", start_date=datetime.now(UTC).date())
    return QuestCompletion.objects.create(
        quest=quest, character=character, date=quest.start_date, held_downtime_points=5
    )


def test_turn_on_with_no_choices_clears_quest_once(club, character, player):
    set_feature(club, "downtime", False)
    completion = quest_hold(club, character)
    result = held_points.turn_downtime_on(club, player, pay=[])
    assert result.cleared["quests"].total == 5
    assert not result.paid
    assert held_points.turn_downtime_on(club, player) is None
    assert not DowntimePointEntry.objects.exists()

    record = ClearedHeldPoints.objects.for_club(club).get()
    assert record.character == character
    assert record.character_name == character.name
    assert record.cleared_by == player
    assert record.cleared_at
    assert record.reason == "Reward for quest The tower"
    assert record.source == f"quest:{completion.pk}"
    assert record.points == 5
    assert record.line == "quests"


def test_preview_and_settle_by_line(club, character, player, other_club):
    club.timezone = "America/Los_Angeles"
    club.save(update_fields=["timezone"])
    set_feature(club, "downtime", False)
    now = datetime(2026, 6, 1, 1, tzinfo=UTC)
    future = now + timedelta(hours=1)
    upcoming = PlaySession.objects.create(club=club, title="Forest", starts_at=future)
    canceled = PlaySession.objects.create(club=club, title="Lake", starts_at=future, cancelled=True)
    started = PlaySession.objects.create(club=club, title="Town", starts_at=now)
    for session in (started, canceled, upcoming):
        SessionRsvpAward.objects.create(session=session, character=character, held_points=2)
    SessionAward.objects.create(session=started, character=character, points=0, held_points=4)
    SessionAward.objects.create(session=canceled, character=character, points=3, held_points=1)
    quest_hold(club, character)

    lines = held_points.held_summary(club, now)
    assert list(lines) == ["upcoming_rsvp", "past_rsvp", "attendance", "quests"]
    assert not held_points.held_summary(other_club, now)
    local = date_format(now.date() - timedelta(days=1), "DATE_FORMAT")
    assert lines["upcoming_rsvp"].items[0].reason == f"RSVP for Forest on {local}"
    assert [item.row.session for item in lines["past_rsvp"].items] == [started, canceled]
    assert lines["past_rsvp"].character_count == 1
    attendance = lines["attendance"]
    assert attendance.total == 2
    assert attendance.taken_back == -2
    assert [item.reason for item in attendance.items] == [
        f"Attended Town on {local}",
        f"Correction for Lake on {local}",
    ]
    assert lines["quests"].total == 5
    held_points.settle_held_points(club, player, [], now)
    assert held_points.held_summary(club, now) == lines
    assert not ClearedHeldPoints.objects.exists()

    set_feature(club, "downtime", True)
    result = held_points.settle_held_points(club, player, ["quests"], now)
    assert result.paid["upcoming_rsvp"].total == 2
    assert result.paid["quests"].total == 5
    assert result.cleared["past_rsvp"].total == 4
    assert result.cleared["attendance"].character_count == 1
    assert sorted(DowntimePointEntry.objects.values_list("delta", flat=True)) == [2, 5]
    assert set(ClearedHeldPoints.objects.values_list("source", "points")) == {
        (f"play_session_rsvp:{started.pk}", 2),
        (f"play_session_rsvp:{canceled.pk}", 2),
        (f"play_session:{started.pk}", 4),
        (f"play_session:{canceled.pk}", -2),
    }
    assert not held_points.held_summary(club)
    assert held_points.pay_all_held_points(club, player) == held_points.Settlement()
    assert ClearedHeldPoints.objects.count() == 4
    assert DowntimePointEntry.objects.count() == 2


def test_correction_stays_held_until_character_can_pay(club, character, player):
    session = PlaySession.objects.create(club=club, title="Town", starts_at=datetime.now(UTC))
    correction = SessionAward.objects.create(
        session=session, character=character, points=4, held_points=1
    )
    quest_hold(club, character)
    result = held_points.pay_all_held_points(club, player)
    assert [item.row for item in result.failed] == [correction]
    assert result.paid["quests"].total == 5
    correction.refresh_from_db()
    assert correction.held_points == 1
    assert correction.points == 4
    assert not ClearedHeldPoints.objects.exists()

    retry = held_points.settle_held_points(club, player, ["attendance"])
    assert retry.paid["attendance"].total == -3
    assert not retry.failed
    correction.refresh_from_db()
    assert correction.held_points is None
    assert correction.points == 1
    assert not held_points.held_summary(club)


def test_turn_on_rolls_back_switch_payout_and_clear_on_error(club, character, player, monkeypatch):
    set_feature(club, "downtime", False)
    for days in (1, -1):
        session = PlaySession.objects.create(
            club=club, title="Town", starts_at=datetime.now(UTC) + timedelta(days=days)
        )
        SessionRsvpAward.objects.create(session=session, character=character, held_points=2)
    quest_hold(club, character)

    def fail_reward(*args):
        raise RuntimeError("Quest payout failed")

    monkeypatch.setattr(held_points, "pay_quest_points", fail_reward)
    with pytest.raises(RuntimeError, match="Quest payout failed"):
        held_points.turn_downtime_on(club, player, pay=["quests"])

    club.refresh_from_db()
    assert "downtime" in club.disabled_features
    assert not DowntimePointEntry.objects.exists()
    assert not ClearedHeldPoints.objects.exists()
    assert list(held_points.held_summary(club)) == ["upcoming_rsvp", "past_rsvp", "quests"]


def _past_session(club, title="Lake"):
    return PlaySession.objects.create(
        club=club, title=title, starts_at=datetime.now(UTC) - timedelta(days=1)
    )


def test_details_label_and_total_text(club, character):
    quest_hold(club, character)
    past = _past_session(club)
    SessionAward.objects.create(session=past, character=character, points=4, held_points=3)
    SessionRsvpAward.objects.create(session=past, character=character, held_points=1)
    lines = held_points.held_summary(club)
    assert lines["past_rsvp"].details_label == "RSVPs for past or canceled sessions"
    assert lines["attendance"].details_label == "attendance at past sessions"
    assert lines["attendance"].total_text == "takes back 1 point from 1 character"
    assert lines["quests"].total_text == "5 points for 1 character"
    assert lines["past_rsvp"].total_text == "1 point for 1 character"


def test_short_marks_correction_without_enough_points(club, character):
    quest_hold(club, character)
    SessionAward.objects.create(
        session=_past_session(club), character=character, points=4, held_points=1
    )
    lines = held_points.held_summary(club)
    assert [item.short for item in lines["attendance"].items] == [True]
    assert len(lines["attendance"].short_items) == 1
    assert not lines["quests"].short_items


def test_short_ignores_correction_covered_by_rsvp(club, character):
    past = _past_session(club)
    SessionRsvpAward.objects.create(session=past, character=character, held_points=1)
    SessionAward.objects.create(session=past, character=character, points=1, held_points=0)
    lines = held_points.held_summary(club)
    assert not any(line.short_items for line in lines.values())
