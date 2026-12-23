from datetime import UTC, datetime, timedelta

import pytest
from django.db import transaction
from django.utils import timezone

from achievements import services
from achievements.models import AchievementState, CharacterAchievement
from achievements.rules import Rule, all_rules, register
from play_sessions.models import PlaySession, SessionAttendance
from player_characters.models import Character
from player_items.models import PlayerNotice


def _session(club, days_ago, hour=12):
    start = (timezone.now() - timedelta(days=days_ago)).replace(
        hour=hour, minute=0, second=0, microsecond=0
    )
    return PlaySession.objects.create(
        club=club, title="S", starts_at=start, ends_at=start + timedelta(hours=3)
    )


def _play(club, character, count, played=True):
    sessions = [_session(club, 100 - i) for i in range(count)]
    for s in sessions:
        SessionAttendance.objects.create(session=s, character=character, played=played)
    return sessions


@pytest.mark.story("U531")
def test_attendance_rules_earn_by_count(club, character):
    _play(club, character, 5)
    services.sync(character)
    assert set(character.achievements.values_list("key", flat=True)) == {
        "sessions_1",
        "sessions_5",
    }


@pytest.mark.story("U531")
def test_earned_on_is_club_local_day_of_nth_session(club, character):
    club.timezone = "Pacific/Auckland"
    club.save()
    start = datetime(2025, 3, 1, 20, 0, tzinfo=UTC)  # 2025-03-02 09:00 in Auckland
    s = PlaySession.objects.create(club=club, title="S", starts_at=start)
    SessionAttendance.objects.create(session=s, character=character, played=True)
    services.sync(character)
    assert character.achievements.get(key="sessions_1").earned_on.isoformat() == "2025-03-02"


@pytest.mark.story("U531")
def test_unplayed_cancelled_and_future_sessions_do_not_count(club, character):
    _play(club, character, 1, played=False)
    cancelled = _session(club, 3)
    cancelled.cancelled = True
    cancelled.save()
    SessionAttendance.objects.create(session=cancelled, character=character, played=True)
    future = PlaySession.objects.create(
        club=club, title="F", starts_at=timezone.now() + timedelta(days=3)
    )
    SessionAttendance.objects.create(session=future, character=character, played=True)
    assert services.sync(character) == []


@pytest.mark.story("U532")
def test_25_sessions_backfill_without_notice(club, character):
    _play(club, character, 25)
    AchievementState.objects.filter(character=character).delete()
    PlayerNotice.objects.all().delete()
    services.sync(character)
    rows = character.achievements.all()
    assert rows.count() == 4
    assert all(r.backfilled for r in rows)
    assert PlayerNotice.objects.count() == 0


@pytest.mark.story("U532")
def test_unknown_rule_key_backfills_silently(club, character):
    _play(club, character, 1)
    AchievementState.objects.filter(character=character).update(known_rules=[])
    services.sync(character)
    assert character.achievements.get(key="sessions_1").backfilled
    assert PlayerNotice.objects.count() == 0


@pytest.mark.story("U532")
def test_achievements_for_without_state_is_silent(club, character):
    _play(club, character, 1)
    AchievementState.objects.filter(character=character).delete()
    rows = services.achievements_for(character)
    assert [r.key for r in rows] == ["sessions_1"]
    assert PlayerNotice.objects.count() == 0


@pytest.mark.story("U533")
def test_new_character_state_knows_every_rule(club, player):
    from accounts.models import Membership

    owner = Membership.objects.get(user=player, club=club)
    c = Character.objects.create(club=club, owner=owner, name="Nia")
    assert set(c.achievement_state.known_rules) == {r.key for r in all_rules()}


@pytest.mark.story("U533")
def test_trigger_runs_one_sync_and_one_notice(
    club, character, monkeypatch, django_capture_on_commit_callbacks
):
    transaction.get_connection().run_on_commit.clear()  # the fixture saved the character
    calls = []
    real = services.sync
    monkeypatch.setattr(services, "sync", lambda c, **kw: calls.append(c.pk) or real(c, **kw))
    s1, s2 = _session(club, 5), _session(club, 4)
    with django_capture_on_commit_callbacks(execute=True):
        with transaction.atomic():
            SessionAttendance.objects.create(session=s1, character=character, played=True)
            SessionAttendance.objects.create(session=s2, character=character, played=True)
    assert calls == [character.pk]
    notice = PlayerNotice.objects.get()
    assert notice.kind == PlayerNotice.Kind.GENERIC
    assert notice.membership_id == character.owner_id
    assert "First steps" in notice.text


@pytest.mark.story("U533")
def test_two_new_rules_give_one_notice(club, character):
    _play(club, character, 5)
    services.sync(character)
    # State is current, so both rules look new only if they were known; reset rows.
    CharacterAchievement.objects.all().delete()
    PlayerNotice.objects.all().delete()
    services.sync(character)
    notice = PlayerNotice.objects.get()
    assert "2 achievements" in notice.text
    assert "First steps" in notice.text and "Regular" in notice.text


@pytest.mark.story("U533")
def test_archived_character_gets_rows_but_no_notice(club, character):
    _play(club, character, 1)
    character.archived_at = timezone.now()
    character.save()
    services.sync(character)
    assert character.achievements.count() == 1
    assert PlayerNotice.objects.count() == 0


@pytest.mark.story("U531")
def test_give_and_remove(club, character, game_master, other_club):
    from accounts.models import Membership

    gm = Membership.objects.get(user=game_master, club=club)
    row = services.give(character, " Brave ", " Held the bridge ", gm)
    assert (row.title, row.given_by_id, row.key) == ("Brave", gm.pk, "")
    assert (
        PlayerNotice.objects.get().text
        == f"A game master gave {character.name} an achievement: Brave."
    )
    for title, note in (("", "x"), ("x", ""), ("t" * 61, "x"), ("x", "n" * 201)):
        with pytest.raises(ValueError):
            services.give(character, title, note, gm)
    foreign = Membership.objects.create(user=game_master, club=other_club)
    with pytest.raises(ValueError):
        services.give(character, "x", "y", foreign)
    services.remove(row)
    assert not character.achievements.exists()
    _play(club, character, 1)
    services.sync(character)
    with pytest.raises(ValueError):
        services.remove(character.achievements.get(key="sessions_1"))


@pytest.mark.story("U531")
def test_registry_order_and_duplicate_key():
    keys = [r.key for r in all_rules()]
    assert keys[:4] == ["sessions_1", "sessions_5", "sessions_10", "sessions_25"]
    with pytest.raises(ValueError):
        register(
            Rule("sessions_1", "x", "x", "sessions", 1, lambda c: None),
        )
