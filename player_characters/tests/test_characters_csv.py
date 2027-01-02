"""Tests for the character list CSV (U593)."""

import csv
import io

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from items.models import Item
from ledger.models import LedgerEntry, LedgerLine
from play_sessions.core import club_today
from player_characters.models import Character
from player_characters.views.characters_csv import HEADER

pytestmark = [pytest.mark.story("U593"), pytest.mark.django_db]


def _url(club):
    return reverse("characters:export_csv", kwargs={"club_slug": club.slug})


def _rows(response):
    text = b"".join(response.streaming_content).decode("utf-8-sig")
    return list(csv.DictReader(io.StringIO(text)))


def _owner(club, user):
    return Membership.objects.get(user=user, club=club)


def _give(club, character, coins=0, item=None, quantity=0):
    entry = LedgerEntry.objects.create(club=club, character=character, kind=LedgerEntry.Kind.AWARD)
    LedgerLine.objects.create(entry=entry, coins=coins, item=item, quantity=quantity)


def test_admin_downloads_file(club, club_admin_client, character):
    response = club_admin_client.get(_url(club))
    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/csv")
    name = f"characters-{club.slug}-{club_today(club).isoformat()}.csv"
    assert name in response["Content-Disposition"]
    raw = b"".join(response.streaming_content).decode("utf-8")
    assert raw.startswith("﻿" + ",".join(HEADER))


def test_status_coins_and_items_include_dead_and_archived(club, club_admin_client, player):
    owner = _owner(club, player)
    now = timezone.now()
    living = Character.objects.create(club=club, owner=owner, name="Alive", level=3, xp=10)
    dead = Character.objects.create(
        club=club, owner=owner, name="Dead", died_on=now.date(), char_class="Fighter"
    )
    gone = Character.objects.create(
        club=club, owner=owner, name="Gone", archived_at=now, died_on=now.date()
    )
    sword = Item.objects.create(club=club, name="Sword", value_cp=1500)
    _give(club, living, coins=1234)
    _give(club, dead, coins=500, item=sword, quantity=2)
    _give(club, gone, coins=100, item=sword, quantity=1)
    rows = {r["name"]: r for r in _rows(club_admin_client.get(_url(club)))}
    assert rows["Alive"]["status"] == "living"
    assert rows["Alive"]["coins_gp"] == "12.34"
    assert rows["Alive"]["level"] == "3"
    assert rows["Alive"]["player"] == "Player"
    assert rows["Dead"]["status"] == "dead"
    assert rows["Dead"]["coins_gp"] == "5.00"
    assert rows["Dead"]["held_item_value_gp"] == "30.00"
    assert rows["Dead"]["classes"] == "Fighter"
    assert rows["Gone"]["status"] == "archived"
    assert rows["Gone"]["held_item_value_gp"] == "15.00"


@pytest.mark.parametrize("who", ["game_master", "player"])
def test_non_admin_gets_403(club, login, request, who):
    user = request.getfixturevalue(who)
    assert login(user).get(_url(club)).status_code == 403


def test_other_club_never_shows(club, other_club, club_admin_client, player):
    other_user = Membership.objects.create(user=player, club=other_club)
    foreign = Character.objects.create(club=other_club, owner=other_user, name="Foreign")
    _give(other_club, foreign, coins=999)
    Character.objects.create(club=club, owner=_owner(club, player), name="Mine")
    names = [r["name"] for r in _rows(club_admin_client.get(_url(club)))]
    assert names == ["Mine"]


def test_formula_name_is_guarded(club, club_admin_client, player):
    Character.objects.create(club=club, owner=_owner(club, player), name="=SUM(A1)")
    text = b"".join(club_admin_client.get(_url(club)).streaming_content).decode("utf-8")
    assert "'=SUM(A1)" in text


def test_query_count_is_fixed(club, club_admin_client, player):
    owner = _owner(club, player)
    rope = Item.objects.create(club=club, name="Rope", value_cp=100)

    def count():
        with CaptureQueriesContext(connection) as ctx:
            _rows(club_admin_client.get(_url(club)))
        return len(ctx)

    first = Character.objects.create(club=club, owner=owner, name="One")
    _give(club, first, coins=10, item=rope, quantity=1)
    count()  # warm per-process caches
    one = count()
    for i in range(3):
        extra = Character.objects.create(club=club, owner=owner, name=f"Extra {i}")
        _give(club, extra, coins=10 * i, item=rope, quantity=i + 1)
    assert count() == one
