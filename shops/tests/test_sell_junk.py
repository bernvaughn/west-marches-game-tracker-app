import json
from datetime import date

import pytest
from django.urls import reverse

from accounts.models import Membership
from items.models import Item
from ledger.models import LedgerEntry
from ledger.services import Line, available_coins, item_quantities, record
from ledger.tests.helpers import coin_plain
from player_characters.junk import junk_rows, set_junk
from player_characters.models import Character
from quests.models import Quest, QuestRequirement
from shops.models import Rotation, Shop
from shops.selling import SellLineError, sell_many
from shops.services import ShopError

pytestmark = [pytest.mark.story("U47"), pytest.mark.django_db]


@pytest.fixture
def torch(club):
    return Item.objects.create(club=club, name="Torch", value_cp=10)


@pytest.fixture
def foreign_item(other_club):
    return Item.objects.create(club=other_club, name="Foreign Rope", value_cp=100)


@pytest.fixture
def junked(character, item, torch, player, always_open):
    record(character, "award", [Line(item=item, quantity=3), Line(item=torch, quantity=4)])
    set_junk(character, item, 3, player)
    set_junk(character, torch, 4, player)
    return character


def test_sell_many_sells_all_and_reduces_junk(junked, shop, item, torch, player):
    sell_many(junked, shop, [(item, 2), (torch, 4)], actor=player)
    assert item_quantities(junked)[item.pk] == 1
    assert item_quantities(junked).get(torch.pk, 0) == 0
    assert available_coins(junked) == 100 + 20
    assert [(r.item, r.quantity) for r in junk_rows(junked)] == [(item, 1)]


def test_one_bad_line_sells_nothing(junked, shop, item, torch, player, foreign_item):
    entries = LedgerEntry.objects.count()
    with pytest.raises(SellLineError):
        sell_many(junked, shop, [(item, 1), (torch, 99)], actor=player)
    with pytest.raises(SellLineError):
        sell_many(junked, shop, [(item, 1), (foreign_item, 1)], actor=player)
    assert LedgerEntry.objects.count() == entries
    assert {r.item: r.quantity for r in junk_rows(junked)} == {item: 3, torch: 4}


def test_no_lines_and_closed_shop(junked, shop, item, closed_shop):
    with pytest.raises(ShopError):
        sell_many(junked, shop, [])
    with pytest.raises(ShopError, match="closed"):
        sell_many(junked, closed_shop, [(item, 1)])
    assert len(junk_rows(junked)) == 2


def test_view_lists_rows_ticked_and_quest_unticked(
    club, login, player, junked, shop, item, sell_junk_url
):
    quest = Quest.objects.create(club=club, name="Rope Run")
    QuestRequirement.objects.create(quest=quest, item=item, quantity=1)
    c = login(player)
    body = c.get(sell_junk_url(club.slug, shop.pk), HTTP_HX_REQUEST="true").content.decode()
    assert "Needed for quest: Rope Run" in body
    assert f'value="{item.pk}" id="junk-tick-{item.pk}" aria-label' in body
    assert "checked" not in body.split(f'id="junk-tick-{item.pk}"')[1].split(">")[0]


def test_post_sells_only_ticked(club, login, player, junked, shop, item, torch, sell_junk_url):
    c = login(player)
    r = c.post(
        sell_junk_url(club.slug, shop.pk),
        {"item": [torch.pk], f"qty_{torch.pk}": "3", f"qty_{item.pk}": "3"},
        HTTP_HX_REQUEST="true",
    )
    assert r.status_code == 204
    assert "HX-Redirect" not in r.headers
    trigger = json.loads(r.headers["HX-Trigger"])
    for name in ("appModalClose", "shopStockChanged", "junkChanged", "sheetInventoryChanged"):
        assert trigger[name]
    assert trigger["toast"]["type"] == "success"
    assert trigger["toast"]["message"].startswith("Sold junk to")
    assert item_quantities(junked)[item.pk] == 3
    assert item_quantities(junked)[torch.pk] == 1
    assert [(x.item, x.quantity) for x in junk_rows(junked)] == [(item, 3), (torch, 1)]


@pytest.mark.story("U963")
def test_htmx_sale_queues_no_message_for_later(
    club, login, player, junked, shop, torch, sell_junk_url
):
    c = login(player)
    c.post(
        sell_junk_url(club.slug, shop.pk),
        {"item": [torch.pk], f"qty_{torch.pk}": "3"},
        HTTP_HX_REQUEST="true",
    )
    page = c.get(reverse("shops:detail", args=[club.slug, shop.pk]))
    assert "Sold junk" not in page.content.decode()


@pytest.mark.story("U963")
def test_plain_post_redirects_and_shows_message_once(
    club, login, player, junked, shop, torch, sell_junk_url
):
    c = login(player)
    shop_url = reverse("shops:detail", args=[club.slug, shop.pk])
    r = c.post(sell_junk_url(club.slug, shop.pk), {"item": [torch.pk], f"qty_{torch.pk}": "3"})
    assert r.status_code == 302
    assert r.headers["Location"] == shop_url
    assert c.get(shop_url).content.decode().count("Sold junk to") == 1


def test_error_shown_and_nothing_sold(
    club, login, player, junked, shop, item, torch, sell_junk_url
):
    record(junked, "adjustment", [Line(item=torch, quantity=-4)])
    c = login(player)
    r = c.post(
        sell_junk_url(club.slug, shop.pk),
        {"item": [item.pk, torch.pk], f"qty_{item.pk}": "1", f"qty_{torch.pk}": "1"},
        HTTP_HX_REQUEST="true",
    )
    assert r.status_code == 200
    assert item_quantities(junked)[item.pk] == 3


def test_none_ticked_and_bad_quantity(club, login, player, junked, shop, item, sell_junk_url):
    c = login(player)
    assert (
        "Tick at least one item." in c.post(sell_junk_url(club.slug, shop.pk), {}).content.decode()
    )
    r = c.post(sell_junk_url(club.slug, shop.pk), {"item": [item.pk], f"qty_{item.pk}": "9"})
    assert r.status_code == 200 and item_quantities(junked)[item.pk] == 3


def test_foreign_item_id_refused(club, login, player, junked, shop, foreign_item, sell_junk_url):
    c = login(player)
    r = c.post(
        sell_junk_url(club.slug, shop.pk),
        {"item": [foreign_item.pk], f"qty_{foreign_item.pk}": "1"},
    )
    assert r.status_code == 200
    assert len(junk_rows(junked)) == 2


def test_cross_club_shop_404_and_closed_404(
    club, login, player, junked, other_shop, closed_shop, sell_junk_url
):
    c = login(player)
    assert c.get(sell_junk_url(club.slug, other_shop.pk)).status_code == 404
    assert c.get(sell_junk_url(club.slug, closed_shop.pk)).status_code == 404


def test_no_character_empty_state(club, login, other_player, always_open, shop, sell_junk_url):
    body = login(other_player).get(sell_junk_url(club.slug, shop.pk)).content.decode()
    assert "no character" in body


def test_shop_page_and_buy_modal_junk_lines(club, login, player, junked, shop, item, stock):
    c = login(player)
    body = c.get(reverse("shops:detail", args=[club.slug, shop.pk])).content.decode()
    assert "Junk: " in body and "sells here for" in body and "Sell junk" in body
    buy = c.get(reverse("shops:buy", args=[club.slug, shop.pk, stock.pk])).content.decode()
    assert "Junk: " not in buy  # the buy sheet shows junk only when the player is short


def test_total_follows_ticks_and_quantities(
    club, login, player, junked, shop, item, torch, sell_junk_url
):
    c = login(player)

    def total(params):
        body = c.get(
            sell_junk_url(club.slug, shop.pk), {"recalc": "1", **params}, HTTP_HX_REQUEST="true"
        )
        body = coin_plain(body.content.decode())
        return body[body.index('id="junk-total"') :].split("</p>")[0]

    assert "0 cp" in total({f"qty_{item.pk}": "3", f"qty_{torch.pk}": "4"})
    assert "1 gp</span></strong>" in total(
        {"item": [item.pk], f"qty_{item.pk}": "2", f"qty_{torch.pk}": "4"}
    )
    both = {"item": [item.pk, torch.pk], f"qty_{item.pk}": "2", f"qty_{torch.pk}": "4"}
    assert "2 sp" in total(both)


def pick_url(club):
    return reverse("shops:sell_junk_pick", args=[club.slug])


def test_pick_shop_no_shops_shows_no_shops_message(club, login, player, character):
    body = login(player).get(pick_url(club), HTTP_HX_REQUEST="true").content.decode()
    assert "No shops are open right now" in body


@pytest.mark.story("U963")
def test_pick_shop_single_shop_shows_modal_for_htmx(club, login, player, junked, shop):
    r = login(player).get(pick_url(club), HTTP_HX_REQUEST="true")
    assert r.status_code == 200
    form_url = reverse("shops:sell_junk", args=[club.slug, shop.pk])
    assert f'hx-post="{form_url}"' in r.content.decode()


@pytest.mark.story("U963")
def test_pick_shop_single_shop_redirects_plain(club, login, player, junked, shop):
    r = login(player).get(pick_url(club))
    assert r.status_code == 302
    assert r.headers["Location"] == reverse("shops:sell_junk", args=[club.slug, shop.pk])


def test_pick_shop_multiple_shops_shows_picker(club, login, player, junked, shop):
    second_shop = Shop.objects.create(club=club, name="Second Shop")
    Rotation.objects.create(club=club, name="Open", open_date=date(2000, 1, 1)).shops.add(
        shop, second_shop
    )
    body = login(player).get(pick_url(club), HTTP_HX_REQUEST="true").content.decode()
    assert "Sell junk — pick a shop" in body
    assert "Second Shop" in body


def detail_url(club, character):
    return reverse("characters:detail", args=[club.slug, character.pk])


def test_owner_sees_sell_junk_button(club, login, player, junked):
    body = login(player).get(detail_url(club, junked)).content.decode()
    assert "Sell junk" in body


def test_game_master_sees_no_sell_junk_button(club, login, player, game_master, junked):
    body = login(game_master).get(detail_url(club, junked)).content.decode()
    assert "Sell junk" not in body


def test_other_player_sees_no_sell_junk_button(club, login, other_player, junked):
    body = login(other_player).get(detail_url(club, junked)).content.decode()
    assert "Sell junk" not in body


def test_unselected_character_sheet_hides_sell_junk_button(club, login, player, character, item):
    owner = Membership.objects.get(user=player, club=club)
    other = Character.objects.create(club=club, owner=owner, name="Brannoc")
    record(other, "award", [Line(item=item, quantity=3)])
    set_junk(other, item, 3, player)
    body = login(player).get(detail_url(club, other)).content.decode()
    assert "Sell junk" not in body
