"""Tests for the junk for sale card (U178).

Only open shops with listings count; ranking is by total listed value with
the item count shown; everyone sees amounts; rows link to the public shop;
held items are excluded as in ``player_shop.listed_rows``.
"""

import re

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership, User
from items.models import Item
from ledger.coins import format_coins
from ledger.services import Line, record
from ledger.tests.helpers import coin_plain
from player_characters import player_shop
from player_characters.models import Character, JunkMark
from player_characters.stats import request_viewer
from player_characters.stats.cards.junk_for_sale import build
from player_characters.stats.viewer import Viewer

pytestmark = [pytest.mark.story("U178"), pytest.mark.django_db]


def _owner(club, user):
    return Membership.objects.get(user=user, club=club)


def _open_shop(club, owner, name, marks):
    """Create a character, award the items, mark them junk and open the shop.

    ``marks`` is a list of ``(item, quantity)`` pairs.
    """
    char = Character.objects.create(club=club, owner=owner, name=name)
    for item, qty in marks:
        record(char, "award", [Line(item=item, quantity=qty)])
        JunkMark.objects.create(character=char, item=item, quantity=qty)
    char.shop_open = True
    char.save()
    return char


def _other_owner(club, user):
    return Membership.objects.create(
        user=User.objects.create_user(f"{user}@example.com", password="pw", display_name=user),
        club=club,
    )


# ---------------------------------------------------------------------------
# Which shops appear on the card
# ---------------------------------------------------------------------------
def test_open_shop_with_listings_is_on_card(club, player, item):
    owner = _owner(club, player)
    char = _open_shop(club, owner, "Aria", [(item, 3)])
    viewer = request_viewer(_request(player, club))
    rows = build(club, viewer)["rows"]

    assert len(rows) == 1
    row = rows[0]
    assert row["name"] == "Aria"
    assert row["count"] == 3
    assert row["total_cp"] == 300  # 3 Rope at 100 cp each
    assert row["url"] == reverse("shops:player_shop", args=[club.slug, char.pk])


def test_closed_shop_with_junk_is_not_on_card(club, player, item):
    owner = _owner(club, player)
    char = _open_shop(club, owner, "Aria", [(item, 3)])
    char.shop_open = False
    char.save()

    assert build(club, request_viewer(_request(player, club)))["rows"] == []


def test_open_shop_with_no_junk_is_not_on_card(club, player, item):
    owner = _owner(club, player)
    char = Character.objects.create(club=club, owner=owner, name="Aria")
    record(char, "award", [Line(item=item, quantity=5)])
    char.shop_open = True
    char.save()

    assert build(club, request_viewer(_request(player, club)))["rows"] == []


def test_dead_character_not_on_card(club, player, item):
    owner = _owner(club, player)
    char = _open_shop(club, owner, "Aria", [(item, 3)])
    char.died_on = timezone.localdate()
    char.save()

    assert build(club, request_viewer(_request(player, club)))["rows"] == []


def test_archived_character_not_on_card(club, player, item):
    owner = _owner(club, player)
    char = _open_shop(club, owner, "Aria", [(item, 3)])
    char.archived_at = timezone.now()
    char.save()

    assert build(club, request_viewer(_request(player, club)))["rows"] == []


def test_other_club_character_not_on_card(club, player, other_club, item):
    owner = _owner(club, player)
    _open_shop(club, owner, "Aria", [(item, 3)])
    other_owner = _other_owner(other_club, "other")
    other_item = Item.objects.create(club=other_club, name="Other Rope", value_cp=100)
    _open_shop(other_club, other_owner, "Other", [(other_item, 3)])

    rows = build(club, request_viewer(_request(player, club)))["rows"]
    assert [row["name"] for row in rows] == ["Aria"]


def _request(user, club):
    from django.test import RequestFactory

    request = RequestFactory().get("/")
    request.user = user
    request.club = club
    request.membership = Membership.objects.get(user=user, club=club)
    return request


# ---------------------------------------------------------------------------
# Ranking: by total value, count is sum of quantities, ties share a rank
# ---------------------------------------------------------------------------
def test_ranked_by_total_value_not_count(club, player, item):
    owner = _owner(club, player)
    gem = Item.objects.create(club=club, name="Gem", value_cp=1000)
    _open_shop(club, owner, "Cheap", [(item, 5)])  # 500 cp total, count 5
    _open_shop(club, owner, "Dear", [(gem, 1)])  # 1000 cp total, count 1
    viewer = request_viewer(_request(player, club))
    rows = build(club, viewer)["rows"]

    assert [row["name"] for row in rows] == ["Dear", "Cheap"]
    assert rows[0]["count"] == 1
    assert rows[1]["count"] == 5


def test_item_count_is_sum_of_quantities(club, player, item):
    owner = _owner(club, player)
    _open_shop(club, owner, "Aria", [(item, 4)])
    viewer = request_viewer(_request(player, club))
    row = build(club, viewer)["rows"][0]

    assert row["count"] == 4


def test_tie_shares_rank(club, player, item):
    owner = _owner(club, player)
    _open_shop(club, owner, "Aria", [(item, 2)])
    _open_shop(club, owner, "Borin", [(item, 2)])
    viewer = request_viewer(_request(player, club))
    rows = build(club, viewer)["rows"]

    assert rows[0]["rank"] == rows[1]["rank"] == 1


def test_tied_tenth_place_includes_all_tied(club, player, item):
    owner = _owner(club, player)
    for i in range(11):
        char = Character.objects.create(club=club, owner=owner, name=f"Seller {i}")
        record(char, "award", [Line(item=item, quantity=1)])
        JunkMark.objects.create(character=char, item=item, quantity=1)
        char.shop_open = True
        char.save()
    viewer = request_viewer(_request(player, club))
    rows = build(club, viewer)["rows"]

    assert len(rows) == 11
    assert all(row["rank"] == 1 for row in rows)


# ---------------------------------------------------------------------------
# Privacy: everyone sees amounts
# ---------------------------------------------------------------------------
def test_build_row_has_amount_for_non_staff_viewer(club, player, item):
    owner = _owner(club, player)
    _open_shop(club, owner, "Aria", [(item, 3)])
    viewer = Viewer(sees_amounts=False, is_staff=False)

    assert build(club, viewer)["rows"][0]["total_cp"] == 300


def test_player_and_gm_see_amounts_on_page(club, player, game_master, item, login):
    owner = _owner(club, player)
    _open_shop(club, owner, "Aria", [(item, 3)])
    _open_shop(club, owner, "Borin", [(item, 2)])
    _open_shop(club, owner, "Cade", [(item, 1)])
    expected = format_coins(300)

    for user in (player, game_master):
        resp = login(user).get(reverse("characters:stats", args=[club.slug]))
        assert resp.status_code == 200
        assert expected in coin_plain(resp.content.decode())


# ---------------------------------------------------------------------------
# Rows link to the public shop
# ---------------------------------------------------------------------------
def test_rank_appears_once_per_row(club, player, item, login):
    """The rank is printed once per row (no duplicated native list number)."""
    owner = _owner(club, player)
    _open_shop(club, owner, "Aria", [(item, 3)])
    _open_shop(club, owner, "Borin", [(item, 2)])
    _open_shop(club, owner, "Cade", [(item, 1)])
    resp = login(player).get(reverse("characters:stats", args=[club.slug]))
    assert resp.status_code == 200
    html = resp.content.decode()
    blocks = re.findall(r"<ol class=\"list-unstyled wm-ranked.*?</ol>", html, re.S)
    card = next(b for b in blocks if "Borin" in b)
    assert card.count('<span class="wm-rank">1</span>') == 1
    assert card.count('<span class="wm-rank">2</span>') == 1


def test_rows_link_to_public_shop(club, player, item, login):
    owner = _owner(club, player)
    char = _open_shop(club, owner, "Aria", [(item, 3)])
    viewer = request_viewer(_request(player, club))
    url = reverse("shops:player_shop", args=[club.slug, char.pk])

    assert build(club, viewer)["rows"][0]["url"] == url
    assert login(player).get(url).status_code == 200


# ---------------------------------------------------------------------------
# Held items are excluded as in listed_rows
# ---------------------------------------------------------------------------
def test_held_items_excluded(club, player, item, monkeypatch):
    owner = _owner(club, player)
    _open_shop(club, owner, "Aria", [(item, 5)])  # 5 listed, 500 cp
    viewer = request_viewer(_request(player, club))
    before = build(club, viewer)["rows"][0]
    assert before["count"] == 5
    assert before["total_cp"] == 500

    monkeypatch.setattr(player_shop, "held_items", lambda character: {item.pk: 2})
    after = build(club, viewer)["rows"][0]
    # available = 5 owned - 2 held = 3 listed
    assert after["count"] == 3
    assert after["total_cp"] == 300


def test_fully_held_stack_drops_character(club, player, item, monkeypatch):
    owner = _owner(club, player)
    _open_shop(club, owner, "Aria", [(item, 5)])
    viewer = request_viewer(_request(player, club))
    monkeypatch.setattr(player_shop, "held_items", lambda character: {item.pk: 5})

    assert build(club, viewer)["rows"] == []


# ---------------------------------------------------------------------------
# Stacked items use the bundle (stall) price
# ---------------------------------------------------------------------------
def test_stacked_item_uses_bundle_price(club, player, item):
    owner = _owner(club, player)
    torch = Item.objects.create(
        club=club,
        name="Torch",
        is_stacked=True,
        unit_name="torch",
        value_cp=10,
        value_units=1,
    )
    _open_shop(club, owner, "Aria", [(torch, 4)])
    viewer = request_viewer(_request(player, club))
    row = build(club, viewer)["rows"][0]

    assert row["count"] == 4
    assert row["total_cp"] == player_shop.stall_price(torch, 4)


# ---------------------------------------------------------------------------
# Page rendering
# ---------------------------------------------------------------------------
def test_empty_club_renders_empty_state(club, player, login):
    resp = login(player).get(reverse("characters:stats", args=[club.slug]))
    assert resp.status_code == 200
    assert b"Ranks open shops by the value of their junk." in resp.content


def test_page_query_cost_is_per_open_shop(club, player, login):
    """Opening a shop costs its own two queries only; closed shops add none."""
    from django.db import connection

    owner = _owner(club, player)
    chars = []
    for i in range(3):
        rope = Item.objects.create(club=club, name=f"Rope {i}", value_cp=100)
        char = Character.objects.create(club=club, owner=owner, name=f"Seller {i}")
        record(char, "award", [Line(item=rope, quantity=3)])
        JunkMark.objects.create(character=char, item=rope, quantity=3)
        char.shop_open = True
        char.save()
        chars.append(char)

    client = login(player)
    url = reverse("characters:stats", args=[club.slug])

    def queries_for_get():
        before = len(connection.queries)
        resp = client.get(url)
        assert resp.status_code == 200
        return len(connection.queries) - before

    for c in chars:  # all closed: junk listings cost nothing
        c.shop_open = False
        c.save()
    closed_cost = queries_for_get()

    for c in chars:  # all open: each shop pays for its own listings only
        c.shop_open = True
        c.save()
    open_cost = queries_for_get()

    # One query for the junk marks and one for the owned quantities per shop.
    assert open_cost - closed_cost <= 2 * len(chars)
