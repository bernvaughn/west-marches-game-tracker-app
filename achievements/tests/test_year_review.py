from datetime import UTC, date, datetime, timedelta

import pytest
from django.urls import reverse

from achievements import year_review as yr
from achievements.rules import club_today
from items.models import Item
from ledger.models import LedgerEntry
from ledger.services import Line, record
from map.models import FoundMark, HexMap, Location, LocationCredit, Tile, TileVisit
from play_sessions.models import PlaySession, SessionAttendance

pytestmark = [pytest.mark.django_db, pytest.mark.story("U539")]


def _entry(character, day, kind, lines, note=""):
    return record(character, kind, lines, note=note, date=day)


def _url(club, character, year):
    return reverse("achievements_year:detail", args=[club.slug, character.pk, year])


def test_coins_earned_and_spent_skip_uncounted(club, character):
    year = club_today(club).year
    day = date(year, 2, 1)
    _entry(character, day, LedgerEntry.Kind.AWARD, [Line(coins=500)])
    _entry(character, day, LedgerEntry.Kind.ADJUSTMENT, [Line(coins=900)])
    _entry(character, day, LedgerEntry.Kind.AWARD, [Line(coins=700)], note="Starting equipment")
    _entry(character, date(year - 1, 5, 1), LedgerEntry.Kind.AWARD, [Line(coins=300)])
    _entry(character, day, LedgerEntry.Kind.CONSUMED, [Line(coins=-120)])
    assert yr.coins(character, year) == (500, 120)


def test_best_find_uses_find_kinds_only(club, character):
    year = club_today(club).year
    day = date(year, 2, 1)
    cheap = Item.objects.create(club=club, name="Cheap", value_cp=10)
    gem = Item.objects.create(club=club, name="Gem", value_cp=5000)
    big = Item.objects.create(club=club, name="Bought", value_cp=90000)
    _entry(character, day, LedgerEntry.Kind.AWARD, [Line(item=cheap, quantity=1)])
    _entry(character, day, LedgerEntry.Kind.QUEST_REWARD, [Line(item=gem, quantity=1)])
    _entry(character, day, LedgerEntry.Kind.ADJUSTMENT, [Line(item=big, quantity=1)])
    assert yr.best_find(character, year) == gem


def _tile(club):
    m = HexMap.objects.create(club=club, name="M")
    return m, Tile.objects.get_or_create(map=m, q=0, r=0)[0]


def test_places_skip_null_dates_and_count_credits(club, character):
    year = club_today(club).year
    m, tile = _tile(club)
    TileVisit.objects.create(map=m, q=0, r=0, character=character, date=date(year, 1, 5))
    TileVisit.objects.create(map=m, q=1, r=0, character=character, date=None)
    a = Location.objects.create(tile=tile, name="Alpha")
    b = Location.objects.create(tile=tile, name="Beta")
    c = Location.objects.create(tile=tile, name="Gamma")
    FoundMark.objects.create(location=a, character=character, date=date(year, 3, 1))
    FoundMark.objects.create(location=c, character=character, date=None)
    credit = LocationCredit.objects.create(location=b, kind="first_found", date=date(year, 4, 1))
    credit.characters.add(character)
    assert yr.places(character, year) == (1, ["Alpha", "Beta"])


def test_sessions_use_club_local_year(club, character):
    year = club_today(club).year
    club.timezone = "Pacific/Auckland"
    club.save()
    start = datetime(year - 1, 12, 31, 20, 0, tzinfo=UTC)  # January 1 in Auckland
    s = PlaySession.objects.create(
        club=club, title="NYD", starts_at=start, ends_at=start + timedelta(hours=3)
    )
    SessionAttendance.objects.create(session=s, character=character, played=True)
    assert [t for t, _d in yr.sessions(character, year)] == ["NYD"]
    assert yr.sessions(character, year - 1) == []


def test_owner_sees_coins_and_member_does_not(login, club, player, other_player, character):
    year = club_today(club).year
    day = date(year, 2, 1)
    _entry(character, day, LedgerEntry.Kind.AWARD, [Line(coins=500)])
    owner_page = login(player).get(_url(club, character, year))
    assert owner_page.status_code == 200
    assert "Best find" in owner_page.content.decode()
    assert "Coins" in owner_page.content.decode()
    other = login(other_player).get(_url(club, character, year))
    assert other.status_code == 200
    body = other.content.decode()
    assert "Best find" not in body
    assert ">Coins<" not in body
    assert "Achievements" in body


def test_other_club_is_404(login, club, other_club, character):
    from django.contrib.auth import get_user_model

    from accounts.models import Membership

    year = club_today(club).year
    user = get_user_model().objects.create_user(email="x@example.com", password="p")
    Membership.objects.create(user=user, club=other_club)
    c = login(user)
    assert (
        c.get(
            reverse("achievements_year:detail", args=[other_club.slug, character.pk, year])
        ).status_code
        == 404
    )


def test_years_range_and_picker(login, club, player, character):
    year = club_today(club).year
    client = login(player)
    assert client.get(_url(club, character, year + 1)).status_code == 404
    assert client.get(_url(club, character, year - 1)).status_code == 404
    page = client.get(_url(club, character, year))
    assert 'aria-current="page"' in page.content.decode()
    assert yr.allowed_years(character) == [year]


def test_current_redirects(login, club, player, character):
    year = club_today(club).year
    r = login(player).get(reverse("achievements_year:current", args=[club.slug, character.pk]))
    assert r.status_code == 302
    assert r.url == _url(club, character, year)


def test_feature_off_hides_block(login, club, player, character, monkeypatch):
    from achievements import year_review

    year = club_today(club).year
    monkeypatch.setattr(year_review, "feature_enabled", lambda c, k: k != "quests")
    body = login(player).get(_url(club, character, year)).content.decode()
    assert "Quests done" not in body
    assert "Sessions played" in body


def test_sheet_print_menu_links_year(login, club, player, character):
    body = login(player).get(reverse("characters:detail", args=[club.slug, character.pk]))
    assert reverse("achievements_year:current", args=[club.slug, character.pk]) in (
        body.content.decode()
    )
