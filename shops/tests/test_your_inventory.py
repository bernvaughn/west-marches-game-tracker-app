from datetime import date

import pytest
from django.urls import reverse

from items.models import Item
from ledger.services import Line, record
from ledger.templatetags.coins import coins
from shops.models import Rotation, ShopStock
from shops.services import buy_price
from tests.html_utils import strip_tokens

pytestmark = pytest.mark.django_db


@pytest.fixture
def open_shop(club, shop):
    Rotation.objects.create(club=club, name="Always", open_date=date(2000, 1, 1)).shops.add(shop)
    return shop


def card(client, club, shop, *, query=""):
    url = reverse("shops:detail", args=[club.slug, shop.id])
    b = client.get(url + query).content.decode()
    return b[b.index('id="your-inventory"') :]


@pytest.mark.story("U46")
def test_card_shows_character_coins_items_and_prices(
    login, player, club, open_shop, character, item
):
    record(character, "award", [Line(coins=500), Line(item=item, quantity=3)])
    gem = Item.objects.create(club=club, name="Gem", value_cp=333)
    record(character, "award", [Line(item=gem, quantity=1)])
    ShopStock.objects.create(shop=open_shop, item=gem, quantity=1, buy_percent=80)
    c = card(login(player), club, open_shop)
    assert "Aria" in c and "In open trades" not in c
    assert "Rope" in c and "Gem" in c
    assert buy_price(open_shop, gem) == 333 * 80 // 100
    assert buy_price(open_shop, item) == 50


@pytest.mark.story("U46")
def test_prices_match_buy_price(login, player, club, open_shop, character, item):
    from shops.views.browse import _inventory_context

    gem = Item.objects.create(club=club, name="Gem", value_cp=333)
    record(character, "award", [Line(item=gem, quantity=1), Line(item=item, quantity=1)])
    ShopStock.objects.create(shop=open_shop, item=gem, quantity=1, buy_percent=80)

    rows = _inventory_context(character, open_shop)["inventory_rows"]
    assert {r["item"].pk: r["price"] for r in rows} == {
        gem.pk: buy_price(open_shop, gem),
        item.pk: buy_price(open_shop, item),
    }


@pytest.mark.story("U46")
def test_no_character_state(login, player, club, open_shop):
    c = card(login(player), club, open_shop)
    assert "You have no character in this club." in c
    assert reverse("characters:create", args=[club.slug]) in c


@pytest.mark.story("U46")
def test_other_players_character_never_shown(
    login, player, other_player, club, open_shop, other_character
):
    c = card(login(player), club, open_shop)
    assert "Borin" not in c


@pytest.mark.story("U46")
def test_gm_sees_only_own_character(login, game_master, club, open_shop, character):
    c = strip_tokens(card(login(game_master), club, open_shop))
    assert "Aria" not in c and "You have no character" in c


@pytest.mark.story("U46")
def test_cross_club(login, player, club, other_club, other_shop, open_shop, character):
    assert (
        login(player)
        .get(reverse("shops:detail", args=[other_club.slug, other_shop.id]))
        .status_code
        == 404
    )
    # same card never lists another club's data
    assert "Elsewhere" not in card(login(player), club, open_shop)


@pytest.mark.story("U46")
def test_query_count_flat(login, player, club, open_shop, character, django_assert_max_num_queries):
    client = login(player)
    for n in range(6):
        it = Item.objects.create(club=club, name=f"Thing{n}", value_cp=10 + n)
        record(character, "award", [Line(item=it, quantity=1)])
    # Base ~46 + ~10 for todo_count + 3 for inventory lock lookups
    # + 1 for sell_block_reason, +1 for the live enchantment lines.
    # +2 for item tags prefetch and view-mode helper in stock fragment.
    # +1 for offers_enchanting (the Remove enchantment button).
    # +1 for recording the member's visit (at most once an hour).
    # +10 for the greeting: low stock, club zone, visit lookup and the visit save.
    with django_assert_max_num_queries(77):
        card(client, club, open_shop, query="?view=table")


@pytest.mark.story("U46")
def test_browse_card_shows_sell_price_under_name(login, player, club, open_shop, character, item):
    gem = Item.objects.create(club=club, name="Gem", value_cp=333)
    record(character, "award", [Line(item=item, quantity=1), Line(item=gem, quantity=2)])
    c = card(login(player), club, open_shop)
    assert "wm-inventory-sell" in c
    # one sells-for line per row, each priced at the row's buy price
    assert c.count("wm-inv-sells") == 2
    assert "sells for " + coins(buy_price(open_shop, item)) in c
    assert "sells for " + coins(buy_price(open_shop, gem)) in c
    # the Sells-for column and the sell icon button (row action) are present
    assert "Sells for" in c
    assert "wm-row-actions-cell" in c
    assert "data-app-modal" in c


@pytest.mark.story("U46")
def test_player_shop_card_has_no_inventory_sell(
    login, club, character, other_character, other_player
):
    gem = Item.objects.create(club=club, name="Gem", value_cp=333)
    record(other_character, "award", [Line(item=gem, quantity=1)])
    from player_characters.models import JunkMark

    JunkMark.objects.create(character=other_character, item=gem, quantity=1)
    other_character.shop_open = True
    other_character.save()
    url = reverse("shops:player_shop", args=[club.slug, other_character.pk])
    client = login(other_character.owner.user)
    c = client.get(url).content.decode()
    start = c.index('id="your-inventory"')
    c = c[start:]
    assert "wm-inventory-sell" not in c


@pytest.mark.story("U46")
def test_your_inventory_card_disinherits_htmx_attributes(
    login, player, club, open_shop, character, item
):
    """The inventory card disinherits hx-select/hx-swap/hx-target so modal triggers work."""
    record(character, "award", [Line(item=item, quantity=1)])
    c = card(login(player), club, open_shop)
    # The card function returns from id="your-inventory", so the opening tag starts there
    # Find the end of the opening tag
    start = c.index('id="your-inventory"')
    opening = c[start : c.index(">", start) + 1]
    assert 'hx-disinherit="hx-select hx-swap hx-target"' in opening
