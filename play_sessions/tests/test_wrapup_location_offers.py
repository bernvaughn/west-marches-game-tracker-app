"""The table wrap-up offers a parcel placed at a ticked map location (U2372)."""

from datetime import UTC, datetime

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from accounts.models import Membership
from ledger.models import LootParcel
from map.models import HexMap, Location, Tile
from play_sessions.models import PlayerRSVP, PlaySession, SessionAttendance, SessionTable
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("U2372")]
User = get_user_model()


@pytest.fixture
def session(club):
    return PlaySession.objects.create(
        club=club,
        title="Raid",
        starts_at=datetime(2024, 6, 1, 18, 0, tzinfo=UTC),
        ends_at=datetime(2024, 6, 1, 22, 0, tzinfo=UTC),
    )


@pytest.fixture
def cast(club, session, player):
    m = Membership.objects.get(user=player, club=club)
    PlayerRSVP.objects.create(session=session, member=m, answer="yes")
    out = []
    for name in ("Aria", "Bo"):
        char = Character.objects.create(club=club, owner=m, name=name)
        SessionAttendance.objects.create(session=session, character=char, played=True)
        out.append(char)
    return out


@pytest.fixture
def url(club, session):
    return reverse("play_sessions:wrapup", args=[club.slug, session.pk])


def place(club, name="The Old Watchtower"):
    tile = Tile.objects.create(map=HexMap.objects.create(club=club, name=f"M {name}"), q=1, r=1)
    return Location.objects.create(tile=tile, name=name)


@pytest.fixture
def tower(club):
    return place(club)


def make(club, location, name="Goblin hoard", **extra):
    return LootParcel.objects.create(club=club, name=name, coins=100, location=location, **extra)


def test_ticked_location_offers_its_parcel(login, game_master, url, cast, tower, club):
    make(club, tower, kind="shared")
    body = login(game_master).get(url, {"location": tower.pk}).content.decode()
    assert "The Old Watchtower holds:" in body and "Goblin hoard" in body
    assert "Use this parcel" in body
    assert f'data-offer-location="{tower.pk}"' in body
    assert f'data-offer-location="{tower.pk}" hidden' not in body


def test_unticked_location_row_is_hidden(login, game_master, url, cast, tower, club):
    make(club, tower, kind="shared")
    body = login(game_master).get(url).content.decode()
    assert f'data-offer-location="{tower.pk}" hidden' in body


def test_split_use_starts_split_and_keeps_location(login, game_master, url, cast, tower, club):
    parcel = make(club, tower, kind="shared")
    data = {"once_token": "t1", "split_use": str(parcel.pk), "locations": [str(tower.pk)]}
    resp = login(game_master).post(url, data)
    assert resp.status_code == 200
    assert [p.pk for p in resp.context["form"].split_parcels] == [parcel.pk]
    assert resp.context["offer_location_ids"] == [tower.pk]
    assert resp.context["location_offers"] == []


def test_per_character_link_fills_and_keeps_location(login, game_master, url, cast, tower, club):
    parcel = make(club, tower, one_time=True)
    client = login(game_master)
    offers = client.get(url, {"location": tower.pk, "credit_kind": "explored"}).context[
        "location_offers"
    ]
    link = offers[0]["url"]
    assert f"parcel={parcel.pk}" in link and f"location={tower.pk}" in link
    resp = client.get(link)
    assert resp.context["form"].fields["parcel"].initial == parcel.pk
    assert resp.context["form"]["locations"].value() == [tower.pk]
    assert resp.context["form"]["credit_kind"].value() == "explored"
    assert resp.context["location_offers"] == []


def test_given_out_one_time_parcel_is_not_offered_again(
    login, game_master, url, cast, tower, club, session
):
    parcel = make(club, tower, one_time=True)
    data = {
        "once_token": "t1",
        "recap": "x",
        "parcel": str(parcel.pk),
        "locations": [str(tower.pk)],
        "credit_kind": "discovered",
    }
    for c in cast:
        data[f"c{c.pk}-played"] = "on"
        data[f"items_{c.pk}-TOTAL_FORMS"] = "0"
        data[f"items_{c.pk}-INITIAL_FORMS"] = "0"
        data[f"items_{c.pk}-MIN_NUM_FORMS"] = "0"
        data[f"items_{c.pk}-MAX_NUM_FORMS"] = "20"
    client = login(game_master)
    client.post(url, data)
    parcel.refresh_from_db()
    assert parcel.is_given_out
    other = PlaySession.objects.create(club=club, title="Two", starts_at=session.starts_at)
    other_url = reverse("play_sessions:wrapup", args=[club.slug, other.pk])
    resp = client.get(other_url, {"location": tower.pk})
    assert resp.context["location_offers"] == []


@pytest.mark.story("U2384")
def test_guest_sees_offer_and_read_only_mode_does_not(
    login, club, session, cast, tower, club_admin
):
    make(club, tower, kind="shared")
    guest = User.objects.create_user("g@example.com", password="pw", display_name="Guest")
    Membership.objects.create(user=guest, club=club)
    table = SessionTable.objects.create(session=session, name="G", gm=guest, gm_is_guest=True)
    base = reverse("play_sessions:wrapup", args=[club.slug, session.pk])
    resp = login(guest).get(base, {"table": table.pk, "location": tower.pk})
    assert resp.status_code == 200
    assert "Locations to credit" in resp.content.decode()
    assert "The Old Watchtower holds:" in resp.content.decode()
    assert "Use this parcel" in resp.content.decode()
    resp = login(User.objects.get(pk=cast[0].owner.user_id)).get(base)
    assert "holds:" not in resp.content.decode()


def test_other_club_parcel_and_location_are_ignored(
    login, game_master, url, cast, tower, club, other_club
):
    theirs = place(other_club, "Far Keep")
    make(other_club, theirs, name="Their hoard", kind="shared")
    resp = login(game_master).get(url, {"location": [theirs.pk, tower.pk]})
    body = resp.content.decode()
    assert "Their hoard" not in body and "Far Keep holds" not in body
    assert resp.context["offer_location_ids"] == [tower.pk]
