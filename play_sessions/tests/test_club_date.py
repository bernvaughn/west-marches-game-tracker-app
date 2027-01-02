from datetime import UTC, date, datetime, timedelta
from unittest.mock import patch

import pytest

from ledger.models import LedgerEntry
from ledger.services import Line
from play_sessions.calendar import month_grid, upcoming_list
from play_sessions.hooks_wrapup import next_session_block
from play_sessions.models import PlayerRSVP, PlaySession
from play_sessions.wrapup import WrapupData, save_wrapup, undo_wrapup
from shops.models import Rotation, Shop


@pytest.mark.story("U2507")
def test_calendar_and_departing_shops_on_club_evening(club):
    club.timezone = "America/New_York"
    today = date(2027, 1, 1)
    now = datetime(2027, 1, 2, 1, tzinfo=UTC)
    PlaySession.objects.create(club=club, title="Earlier", starts_at=now - timedelta(hours=4))
    PlaySession.objects.create(club=club, title="Next", starts_at=now + timedelta(days=1))
    shop = Shop.objects.create(club=club, name="Last chance")
    Rotation.objects.create(club=club, name="Market", open_date=today, close_date=today).shops.add(
        shop
    )

    with patch("django.utils.timezone.now", return_value=now):
        grid = month_grid(club, 2027, 1, None)
        assert [d["date"] for week in grid["weeks"] for d in week if d["is_today"]] == [today]
        upcoming = upcoming_list(club, 2027, 1, None)
        assert not upcoming[0]["sessions"][0].is_past
        block = next_session_block(club, now)
        assert [s["name"] for s in block["leaving_shops"]] == [shop.name]


@pytest.mark.story("U2507")
def test_undo_dates_reversal_on_club_day(club, character, game_master, player):
    club.timezone = "Asia/Tokyo"
    club.save(update_fields=["timezone"])
    now = datetime(2027, 1, 1, 23, tzinfo=UTC)
    session = PlaySession.objects.create(club=club, title="Loot", starts_at=now - timedelta(days=2))
    PlayerRSVP.objects.create(
        session=session, member=player.memberships.get(club=club), answer="yes"
    )
    data = WrapupData(played={character: True}, loot={character: [Line(coins=100)]})
    wrapup = save_wrapup(session, game_master, data)
    with patch("django.utils.timezone.now", return_value=now):
        undo_wrapup(wrapup, game_master)
    assert LedgerEntry.objects.get(character=character, kind="reversal").date == date(2027, 1, 2)
