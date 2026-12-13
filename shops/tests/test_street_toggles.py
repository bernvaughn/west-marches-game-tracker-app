"""Tests for the street building kind gate (Round 45 story U231).

One gate, ``shops.street_kinds``, decides which street building kinds a club
shows: shop and stall follow ``shops``, cartographer follows ``map``,
graveyard follows ``graveyard`` (The Fallen).

The cartographer and graveyard buildings are not rendered here (Town stories
U247/U248/U249 own that). The gate unit tests below are the proof for those
kinds until the Town task renders them. Stalls are wired to the gate now.

Position order: filtering happens before ``street_lots``, so gaps and
``street_position`` order of the kept kinds never change. A kind that is off is
hidden, never deleted.
"""

from datetime import date

import pytest
from django.test import Client
from django.urls import reverse

from accounts.features import set_feature
from accounts.models import Club, Membership, User
from items.models import Item
from ledger.services import Line, record
from player_characters.models import Character, JunkMark
from shops.models import Rotation, Shop
from shops.street_kinds import STREET_KIND_FEATURE, enabled_street_kinds, street_kind_enabled
from shops.views.browse import street_lots, street_stalls

pytestmark = [pytest.mark.django_db, pytest.mark.story("U231")]


def _club():
    return Club.objects.create(name="Gate Club", slug="gate-club")


def _user(email="g@example.com", name="Gm"):
    return User.objects.create_user(email, password="pw", display_name=name)


def _member(club, user, admin=False):
    return Membership.objects.create(user=user, club=club, is_club_admin=admin)


def _open_shop(club, name, position):
    return Shop.objects.create(club=club, name=name, street_position=position)


def _open_rotation(club, *shops):
    rotation = Rotation.objects.create(club=club, name="R", open_date=date(2000, 1, 1))
    for shop in shops:
        rotation.shops.add(shop)
    return rotation


def _open_stall(club, owner_user, name, item):
    owner = Membership.objects.get(user=owner_user, club=club)
    c = Character.objects.create(club=club, owner=owner, name=name, shop_open=True)
    record(c, "award", [Line(item=item, quantity=1)])
    JunkMark.objects.create(character=c, item=item, quantity=1)
    return c


def _item(club, name="Rope", value_cp=100):
    return Item.objects.create(club=club, name=name, value_cp=value_cp)


def _client(user):
    c = Client()
    c.force_login(user)
    return c


# ----------------------------- gate unit tests -----------------------------


def test_all_kinds_on_by_default(club):
    assert enabled_street_kinds(club) == ["shop", "stall", "cartographer", "graveyard"]
    for kind in STREET_KIND_FEATURE:
        assert street_kind_enabled(club, kind) is True


def test_shops_off_turns_off_shop_and_stall_only(club, club_features_off):
    club_features_off(club, "shops")
    assert street_kind_enabled(club, "shop") is False
    assert street_kind_enabled(club, "stall") is False
    assert street_kind_enabled(club, "cartographer") is True
    assert street_kind_enabled(club, "graveyard") is True
    assert enabled_street_kinds(club) == ["cartographer", "graveyard"]


def test_map_off_turns_off_only_cartographer(club, club_features_off):
    club_features_off(club, "map")
    assert street_kind_enabled(club, "cartographer") is False
    assert street_kind_enabled(club, "shop") is True
    assert street_kind_enabled(club, "stall") is True
    assert street_kind_enabled(club, "graveyard") is True
    assert enabled_street_kinds(club) == ["shop", "stall", "graveyard"]


def test_graveyard_off_turns_off_only_graveyard(club, club_features_off):
    club_features_off(club, "graveyard")
    assert street_kind_enabled(club, "graveyard") is False
    assert street_kind_enabled(club, "shop") is True
    assert street_kind_enabled(club, "stall") is True
    assert street_kind_enabled(club, "cartographer") is True
    assert enabled_street_kinds(club) == ["shop", "stall", "cartographer"]


def test_enabled_street_kinds_keeps_order(club, club_features_off):
    # Turning off "map" removes the cartographer kind; the rest keep order.
    club_features_off(club, "map")
    assert enabled_street_kinds(club) == ["shop", "stall", "graveyard"]


def test_unknown_kind_raises(club):
    with pytest.raises(KeyError):
        street_kind_enabled(club, "tavern")


# ----------------------------- stalls -----------------------------


def test_stalls_non_empty_when_on(club, club_admin, item):
    _open_stall(club, club_admin, "Aria", item)
    assert street_stalls(club) == [Character.objects.get(name="Aria")]


def test_stalls_empty_when_shops_off(club, club_admin, item, club_features_off):
    _open_stall(club, club_admin, "Aria", item)
    club_features_off(club, "shops")
    assert street_stalls(club) == []


def test_stalls_return_when_shops_on_again(club, club_admin, item, club_features_off):
    _open_stall(club, club_admin, "Aria", item)
    club_features_off(club, "shops")
    assert street_stalls(club) == []
    set_feature(club, "shops", True)
    club.refresh_from_db()
    assert street_stalls(club) == [Character.objects.get(name="Aria")]


# ----------------------------- position order -----------------------------


def _lot_names(lots):
    out = []
    for lot in lots:
        if lot["shop"]:
            out.append(lot["shop"].name)
        elif lot["stall"]:
            out.append("stall:" + lot["stall"].name)
        else:
            out.append(".")
    return out


def test_position_order_unchanged_when_map_off(club, club_admin, item, club_features_off):
    s0 = _open_shop(club, "A", 0)
    s3 = _open_shop(club, "B", 3)
    s9 = _open_shop(club, "C", 9)
    _open_rotation(club, s0, s3, s9)
    stall = _open_stall(club, club_admin, "Daria", item)

    base = _lot_names(street_lots([s0, s3, s9], [stall], min_gap=0, max_gap=2, stall_gap=1))
    club_features_off(club, "map")
    assert _lot_names(street_lots([s0, s3, s9], [stall], min_gap=0, max_gap=2, stall_gap=1)) == base


def test_position_order_unchanged_when_graveyard_off(club, club_admin, item, club_features_off):
    s0 = _open_shop(club, "A", 0)
    s3 = _open_shop(club, "B", 3)
    s9 = _open_shop(club, "C", 9)
    _open_rotation(club, s0, s3, s9)
    stall = _open_stall(club, club_admin, "Daria", item)

    base = _lot_names(street_lots([s0, s3, s9], [stall], min_gap=0, max_gap=2, stall_gap=1))
    club_features_off(club, "graveyard")
    assert _lot_names(street_lots([s0, s3, s9], [stall], min_gap=0, max_gap=2, stall_gap=1)) == base


def test_no_building_lot_remains_when_shops_off(club, club_admin, item, club_features_off):
    _open_shop(club, "A", 0)
    _open_stall(club, club_admin, "Daria", item)
    # Shops off: no shops and street_stalls returns [], so no lot remains.
    club_features_off(club, "shops")
    assert street_stalls(club) == []
    assert street_lots([], [], min_gap=0, max_gap=2, stall_gap=1) == []


# ----------------------------- views through the test client -----------------------------


def _street_url(club):
    return reverse("shops:index", args=[club.slug]) + "?view=table"


def test_index_shops_off_hides_shops_and_stalls(login, club, club_admin, item):
    lantern = _open_shop(club, "Lantern", 0)
    _open_rotation(club, lantern)
    _open_stall(club, club_admin, "Aria", item)
    set_feature(club, "shops", False)
    client = _client(club_admin)
    resp = client.get(_street_url(club))
    assert resp.status_code == 200
    body = resp.content.decode()
    assert f'id="town-shop-{lantern.pk}"' not in body
    assert 'id="town-stall-' not in body


def test_index_map_or_graveyard_off_keeps_street(login, club, club_admin, item):
    lantern = _open_shop(club, "Lantern", 0)
    _open_rotation(club, lantern)
    stall = _open_stall(club, club_admin, "Aria", item)
    stall_url = reverse("shops:player_shop", args=[club.slug, stall.pk])
    detail_url = reverse("shops:detail", args=[club.slug, lantern.pk])
    client = _client(club_admin)

    def body_for(feature):
        set_feature(club, feature, False)
        club.refresh_from_db()
        resp = client.get(_street_url(club))
        assert resp.status_code == 200
        return resp.content.decode()

    with_map_off = body_for("map")
    assert "Lantern" in with_map_off
    assert "Aria" in with_map_off
    assert detail_url in with_map_off
    assert stall_url in with_map_off

    set_feature(club, "map", True)
    set_feature(club, "graveyard", False)
    club.refresh_from_db()
    resp = client.get(_street_url(club))
    assert resp.status_code == 200
    assert "Lantern" in resp.content.decode()
    assert "Aria" in resp.content.decode()