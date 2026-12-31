"""Session XP on the player's Latest awards card."""

from datetime import UTC, datetime

import pytest
from bs4 import BeautifulSoup
from django.urls import reverse

from ledger.services import Line, record
from play_sessions.models import PlaySession, SessionAttendance
from play_sessions.wrapup import WrapupData, save_wrapup, undo_wrapup
from rewards.models import SelfXP

pytestmark = [pytest.mark.django_db, pytest.mark.story("U135")]


@pytest.fixture
def session(club, character):
    club.timezone = "America/New_York"
    club.save(update_fields=["timezone"])
    session = PlaySession.objects.create(
        club=club, title="The Drowned Mill", starts_at=datetime(2026, 12, 31, 1, tzinfo=UTC)
    )
    SessionAttendance.objects.create(session=session, character=character, played=True)
    return session


def _card(client, club):
    response = client.get(reverse("accounts:player_dashboard", args=[club.slug]))
    assert response.status_code == 200
    card = BeautifulSoup(response.content, "html.parser").select_one(".wm-recent-awards")
    return card.get_text(" ", strip=True) if card else ""


@pytest.mark.parametrize("points", [0, 1])
def test_wrapup_xp_with_loot(club, session, character, game_master, login, player, points):
    data = WrapupData(xp={character: 150}, loot={character: [Line(coins=200)]})
    if points:
        data.points[character] = points
    save_wrapup(session, game_master, data)

    card = _card(login(player), club)
    assert "+150 XP, 2 gp" in card
    assert card.count("Wrap-up: The Drowned Mill") == 1 + points
    assert card.count("30 Dec 2026") == 1 + points
    if points:
        assert card.index("+1 downtime point") < card.index("+150 XP")


def test_xp_only_wrapup(club, session, character, game_master, login, player):
    record(character, "award", [Line(coins=100)], note="Oldest award")
    save_wrapup(session, game_master, WrapupData(xp={character: 150}))
    record(character, "award", [Line(coins=300)], note="Newest award")
    card = _card(login(player), club)
    assert card.index("Newest award") < card.index("+150 XP")
    assert "Oldest award" not in card
    assert "30 Dec 2026" in card
    assert "Wrap-up: The Drowned Mill" in card


def test_self_xp_is_not_an_award(club, character, login, player):
    SelfXP.objects.create(character=character, amount=150, added_by=player)
    assert not _card(login(player), club)


def test_undone_wrapup_hides_xp(club, session, character, game_master, login, player):
    wrapup = save_wrapup(session, game_master, WrapupData(xp={character: 150}))
    undo_wrapup(wrapup, game_master)
    assert not _card(login(player), club)
