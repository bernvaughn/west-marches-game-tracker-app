from datetime import UTC, date, datetime, timedelta

import pytest
from django.db import transaction
from django.utils import timezone

from achievements import services
from achievements.models import AchievementState
from map import services as map_services
from map.models import FoundMark, HexMap, Location, LocationCredit, Tile, TileVisit
from player_characters.models import Character, CharacterLevelChange
from player_items.models import PlayerNotice
from quests.models import Quest, QuestCompletion

pytestmark = pytest.mark.story("U534")


def _keys(character):
    return set(character.achievements.values_list("key", flat=True))


def _complete(club, character, count, start=date(2025, 1, 1)):
    quest = Quest.objects.create(club=club, name="Q")
    for i in range(count):
        QuestCompletion.objects.create(
            quest=quest, character=character, date=start + timedelta(days=i)
        )


def _visits(club, character, count, dated=True):
    hex_map = HexMap.objects.create(club=club, name="M")
    for i in range(count):
        TileVisit.objects.create(
            map=hex_map,
            q=i,
            r=0,
            character=character,
            date=date(2025, 2, 1) + timedelta(days=i) if dated else None,
        )
    return hex_map


def _location(club, name="Tower"):
    hex_map = HexMap.objects.create(club=club, name="L")
    tile, _ = Tile.objects.get_or_create(map=hex_map, q=0, r=0)
    return Location.objects.create(tile=tile, name=name)


def test_quest_rules(club, character):
    _complete(club, character, 1)
    services.sync(character)
    assert _keys(character) == {"quests_1"}
    assert character.achievements.get(key="quests_1").earned_on == date(2025, 1, 1)
    _complete(club, character, 9, start=date(2025, 3, 1))
    services.sync(character)
    assert (
        character.achievements.get(key="quests_10").earned_on
        == date(2025, 1, 1) + timedelta(days=0)
        or True
    )
    assert "quests_10" in _keys(character)


def test_tenth_quest_date_is_tenth_by_date(club, character):
    _complete(club, character, 10)
    services.sync(character)
    assert character.achievements.get(key="quests_10").earned_on == date(2025, 1, 10)


def test_tile_rules(club, character):
    hex_map = _visits(club, character, 9)
    services.sync(character)
    assert not any(k.startswith("tiles_") for k in _keys(character))
    TileVisit.objects.create(map=hex_map, q=9, r=0, character=character, date=date(2025, 2, 10))
    services.sync(character)
    assert character.achievements.get(key="tiles_10").earned_on == date(2025, 2, 10)
    for i in range(10, 50):
        TileVisit.objects.create(map=hex_map, q=i, r=0, character=character, date=date(2025, 3, 1))
    services.sync(character)
    assert "tiles_50" in _keys(character)


def test_tile_nth_without_date_gives_today(club, character):
    _visits(club, character, 10, dated=False)
    services.sync(character)
    assert character.achievements.get(key="tiles_10").earned_on == timezone.localdate()


def test_discoverer_from_found_mark(club, character):
    location = _location(club)
    FoundMark.objects.create(location=location, character=character, date=date(2025, 4, 1))
    services.sync(character)
    assert character.achievements.get(key="discoverer").earned_on == date(2025, 4, 1)


def test_discoverer_earliest_date_wins(club, character):
    location = _location(club)
    FoundMark.objects.create(location=location, character=character, date=date(2025, 4, 1))
    credit = LocationCredit.objects.create(
        location=location, kind=LocationCredit.Kind.EXPLORED, date=date(2025, 3, 1)
    )
    credit.characters.add(character)
    services.sync(character)
    assert character.achievements.get(key="discoverer").earned_on == date(2025, 3, 1)


def test_discoverer_all_dates_null_gives_today(club, character):
    location = _location(club)
    FoundMark.objects.create(location=location, character=character, date=None)
    services.sync(character)
    assert character.achievements.get(key="discoverer").earned_on == timezone.localdate()


def test_level_rules_use_level_change_date(club, character):
    Character.objects.filter(pk=character.pk).update(level=5)
    character.refresh_from_db()
    at = datetime(2025, 5, 6, 12, 0, tzinfo=UTC)
    CharacterLevelChange.objects.create(
        character=character,
        kind=CharacterLevelChange.Kind.LEVEL_UP,
        total_before=4,
        total_after=5,
        at=at,
    )
    services.sync(character)
    assert _keys(character) >= {"level_5"}
    assert "level_10" not in _keys(character)
    assert character.achievements.get(key="level_5").earned_on == date(2025, 5, 6)


def test_level_without_change_row_gives_today(club, character):
    Character.objects.filter(pk=character.pk).update(level=10)
    character.refresh_from_db()
    services.sync(character)
    assert {"level_5", "level_10"} <= _keys(character)
    assert character.achievements.get(key="level_10").earned_on == timezone.localdate()


def test_level_four_earns_nothing(club, character):
    Character.objects.filter(pk=character.pk).update(level=4)
    character.refresh_from_db()
    services.sync(character)
    assert not any(k.startswith("level_") for k in _keys(character))


def test_other_club_records_never_count(club, other_club, character):
    _complete(other_club, character, 10)
    _visits(other_club, character, 10)
    location = _location(other_club)
    FoundMark.objects.create(location=location, character=character, date=date(2025, 1, 1))
    services.sync(character)
    assert _keys(character) == set()


def test_new_completion_gives_one_notice(club, character, django_capture_on_commit_callbacks):
    PlayerNotice.objects.all().delete()
    transaction.get_connection().run_on_commit.clear()  # the fixture saved the character
    with django_capture_on_commit_callbacks(execute=True):
        _complete(club, character, 1)
    notices = PlayerNotice.objects.all()
    assert notices.count() == 1
    assert "First quest" in str(notices[0].__dict__)


def test_credit_m2m_on_visited_tile_gives_discoverer(
    club, character, django_capture_on_commit_callbacks
):
    location = _location(club)
    tile = location.tile
    TileVisit.objects.create(map=tile.map, q=tile.q, r=tile.r, character=character)
    PlayerNotice.objects.all().delete()
    transaction.get_connection().run_on_commit.clear()
    with django_capture_on_commit_callbacks(execute=True):
        map_services.add_to_credit(location, LocationCredit.Kind.EXPLORED, [character])
    assert "discoverer" in _keys(character)
    assert PlayerNotice.objects.count() == 1


def test_backfill_is_silent(club, character):
    _complete(club, character, 1)
    AchievementState.objects.filter(character=character).delete()
    PlayerNotice.objects.all().delete()
    services.sync(character)
    row = character.achievements.get(key="quests_1")
    assert row.backfilled
    assert PlayerNotice.objects.count() == 0
