import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from items.models import Item
from ledger.models import LedgerEntry
from ledger.services import Line, available_coins, coin_balance, item_quantities, record
from player_characters import junk, player_shop
from player_characters.models import Character, JunkMark

pytestmark = [pytest.mark.django_db, pytest.mark.story("U66")]
HX = {"HTTP_HX_REQUEST": "true"}


@pytest.fixture
def seller(character, item):
    """Aria owns 5 Rope, marks 3 as junk, shop open."""
    record(character, "award", [Line(item=item, quantity=5)])
    JunkMark.objects.create(character=character, item=item, quantity=3)
    character.shop_open = True
    character.save()
    return character


@pytest.fixture
def buyer(other_character):
    record(other_character, "award", [Line(coins=1000)])
    return other_character


def stall(club, seller):
    return reverse("shops:player_shop", args=[club.slug, seller.pk])


def buy_url(club, seller, item):
    return reverse("shops:player_shop_buy", args=[club.slug, seller.pk, item.pk])


# --- listing -------------------------------------------------------------


def test_listing_is_junk_quantity(seller, item):
    rows = player_shop.listed_rows(seller)
    # Price is the whole-listing price: 3 Rope at 100 cp each = 300 cp.
    assert [(r.item, r.quantity, r.price) for r in rows] == [(item, 3, 300)]
    assert player_shop.has_listing(seller)
    assert player_shop.listed_quantity(seller) == 3


def test_closed_shop_lists_nothing(seller):
    seller.shop_open = False
    seller.save()
    assert player_shop.listed_rows(seller) == []


def test_switch_default_off(character):
    assert character.shop_open is False


# --- stall page ----------------------------------------------------------


def test_stall_page_lists_items_with_buy(login, club, seller, buyer, item):
    resp = login(buyer.owner.user).get(stall(club, seller))
    body = resp.content.decode()
    assert resp.status_code == 200
    assert "Aria&#x27;s stall" in body or "Aria's stall" in body
    assert item.name in body
    assert buy_url(club, seller, item) in body
    assert "Your inventory" in body


def test_closed_stall_404_for_others(login, club, seller, buyer):
    seller.shop_open = False
    seller.save()
    assert login(buyer.owner.user).get(stall(club, seller)).status_code == 404


def test_empty_stall_404_for_others(login, club, seller, buyer):
    JunkMark.objects.all().delete()
    assert login(buyer.owner.user).get(stall(club, seller)).status_code == 404


def test_gm_gets_404_when_closed(login, club, seller, game_master):
    seller.shop_open = False
    seller.save()
    assert login(game_master).get(stall(club, seller)).status_code == 404


def test_owner_sees_own_shop_without_buy(login, club, seller, player, item):
    body = login(player).get(stall(club, seller)).content.decode()
    assert "This is your stall" in body
    assert buy_url(club, seller, item) not in body
    assert reverse("characters:detail", args=[club.slug, seller.pk]) in body


def test_owner_can_open_closed_empty_stall(login, club, character, player):
    resp = login(player).get(stall(club, character))
    assert resp.status_code == 200
    assert "This is your stall" in resp.content.decode()
    assert "closed" in resp.content.decode()


def test_cross_club_isolation(login, club, other_club, seller, buyer, other_player):
    from accounts.models import User

    other_user = User.objects.create_user("x@example.com", password="pw", display_name="X")
    Membership.objects.create(user=other_user, club=other_club)
    c = login(other_user)
    # Other club's slug with this club's character id: 404.
    assert c.get(reverse("shops:player_shop", args=[other_club.slug, seller.pk])).status_code == 404
    item = Item.objects.filter(club=club).first()
    url = reverse("shops:player_shop_buy", args=[other_club.slug, seller.pk, item.pk])
    assert c.get(url).status_code == 404
    assert c.post(url, {"quantity": 1}).status_code == 404
    # Not a member of this club at all: no access.
    assert c.get(stall(club, seller)).status_code in (403, 404)


# --- buying --------------------------------------------------------------


def test_buy_moves_coins_and_items_and_lowers_junk(login, club, seller, buyer, item):
    resp = login(buyer.owner.user).post(buy_url(club, seller, item), {"quantity": 2})
    assert resp.status_code == 302
    assert resp.url == stall(club, seller)
    assert coin_balance(buyer) == 800
    assert coin_balance(seller) == 200
    assert item_quantities(buyer)[item.pk] == 2
    assert item_quantities(seller)[item.pk] == 3
    assert JunkMark.objects.get(character=seller, item=item).quantity == 1
    entries = LedgerEntry.objects.filter(kind="player_shop")
    assert entries.count() == 2
    assert {e.character for e in entries} == {seller, buyer}


def test_buy_last_goes_to_street(login, club, seller, buyer, item):
    resp = login(buyer.owner.user).post(buy_url(club, seller, item), {"quantity": 3})
    assert resp.url == reverse("shops:index", args=[club.slug])
    assert not JunkMark.objects.filter(character=seller).exists()


def test_htmx_buy_returns_redirect_header(login, club, seller, buyer, item):
    resp = login(buyer.owner.user).post(buy_url(club, seller, item), {"quantity": 1}, **HX)
    assert resp.status_code == 204
    assert resp["HX-Redirect"] == stall(club, seller)


def test_plain_buy_page_and_modal(login, club, seller, buyer, item):
    c = login(buyer.owner.user)
    page = c.get(buy_url(club, seller, item)).content.decode()
    assert "<html" in page and "Buying as <strong>Borin" in page
    assert "<dt>For sale</dt><dd>3</dd>" in page
    frag = c.get(buy_url(club, seller, item), **HX).content.decode()
    assert "<html" not in frag and "modal-header" in frag


@pytest.mark.story("U689")
def test_stall_sheet_has_stepper_and_folded_details(login, club, seller, buyer, item):
    c = login(buyer.owner.user)
    frag = c.get(buy_url(club, seller, item), **HX).content.decode()
    assert "wm-modal-sheet" in frag
    assert "data-wm-stepper" in frag
    assert "Quantity" in frag
    assert 'max="3"' in frag
    assert '<details class="wm-price-details">' in frag
    assert "<summary>Price details</summary>" in frag


@pytest.mark.story("U689")
def test_stall_sheet_sentence_follows_quantity(login, club, seller, buyer, item):
    c = login(buyer.owner.user)
    frag = c.get(buy_url(club, seller, item) + "?quantity=2", **HX).content.decode()
    summary = frag.split('id="buy-summary"')[1].split("</div>")[0]
    assert "2 × Rope" in summary
    assert "wm-buy-total" in summary
    assert "You will have" in summary
    assert "wm-buy-short" not in summary


@pytest.mark.story("U689")
def test_stall_sheet_short_case(login, club, seller, other_character, item):
    record(other_character, "award", [Line(coins=100)])
    c = login(other_character.owner.user)
    frag = c.get(buy_url(club, seller, item) + "?quantity=3", **HX).content.decode()
    summary = frag.split('id="buy-summary"')[1].split("</div>")[0]
    assert "You need" in summary and "more." in summary
    assert "You will have" not in summary


@pytest.mark.story("U689")
@pytest.mark.parametrize("bad", ["0", "abc"])
def test_stall_sheet_bad_quantity_has_no_sentence(login, club, seller, buyer, item, bad):
    c = login(buyer.owner.user)
    resp = c.get(buy_url(club, seller, item) + f"?quantity={bad}", **HX)
    assert resp.status_code == 200
    assert "wm-buy-lead" not in resp.content.decode()


def test_more_than_listed_refused(login, club, seller, buyer, item):
    resp = login(buyer.owner.user).post(buy_url(club, seller, item), {"quantity": 4})
    assert resp.status_code == 200
    assert LedgerEntry.objects.filter(kind="player_shop").count() == 0
    assert coin_balance(buyer) == 1000


def test_service_refusals(seller, buyer, item, other_club, second_seller_same_owner):
    with pytest.raises(player_shop.PlayerShopError):
        player_shop.buy_from(buyer, seller, item, 4)
    with pytest.raises(player_shop.PlayerShopError):
        player_shop.buy_from(buyer, seller, item, 0)
    with pytest.raises(player_shop.PlayerShopError, match="your stall"):
        player_shop.buy_from(seller, seller, item, 1)
    with pytest.raises(player_shop.PlayerShopError, match="your stall"):
        player_shop.buy_from(second_seller_same_owner, seller, item, 1)
    foreign = Character.objects.create(
        club=other_club, owner=_foreign_owner(other_club), name="Fenn"
    )
    with pytest.raises(player_shop.PlayerShopError, match="club"):
        player_shop.buy_from(foreign, seller, item, 1)
    seller.shop_open = False
    seller.save()
    with pytest.raises(player_shop.PlayerShopError, match="closed"):
        player_shop.buy_from(buyer, seller, item, 1)
    assert LedgerEntry.objects.filter(kind="player_shop").count() == 0


def _foreign_owner(other_club):
    from accounts.models import User

    user = User.objects.create_user("f@example.com", password="pw", display_name="F")
    return Membership.objects.create(user=user, club=other_club)


@pytest.fixture
def second_seller_same_owner(club, character):
    c = Character.objects.create(club=club, owner=character.owner, name="Brannoc")
    record(c, "award", [Line(coins=1000)])
    return c


def test_own_character_buy_page_refused(login, club, seller, player, item):
    c = login(player)
    body = c.get(buy_url(club, seller, item)).content.decode()
    assert "This is your stall" in body and "Buy as" not in body
    c.post(buy_url(club, seller, item), {"quantity": 1})
    assert LedgerEntry.objects.filter(kind="player_shop").count() == 0


def test_cannot_afford_shown(login, club, seller, other_character, item):
    record(other_character, "award", [Line(coins=50)])
    resp = login(other_character.owner.user).post(buy_url(club, seller, item), {"quantity": 1})
    assert resp.status_code == 200
    assert "cannot afford" in resp.content.decode()
    assert available_coins(other_character) == 50
    assert JunkMark.objects.get(character=seller).quantity == 3


def test_closed_shop_buy_404(login, club, seller, buyer, item):
    seller.shop_open = False
    seller.save()
    assert (
        login(buyer.owner.user).post(buy_url(club, seller, item), {"quantity": 1}).status_code
        == 404
    )


def test_buy_is_atomic(seller, buyer, item, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("boom")

    monkeypatch.setattr(junk, "reduce_junk", boom)
    with pytest.raises(RuntimeError):
        player_shop.buy_from(buyer, seller, item, 1)
    assert LedgerEntry.objects.filter(kind="player_shop").count() == 0
    assert coin_balance(buyer) == 1000


# --- ledger --------------------------------------------------------------


def test_ledgers_show_player_shop_kind(login, club, seller, buyer, item, game_master):
    player_shop.buy_from(buyer, seller, item, 1)
    c = login(game_master)
    for url in (
        reverse("ledger:character_history", args=[club.slug, seller.pk]),
        reverse("ledger:character_history", args=[club.slug, buyer.pk]),
        reverse("ledger:index", args=[club.slug]),
    ):
        assert "Player stall" in c.get(url).content.decode()
    resp = c.get(reverse("ledger:index", args=[club.slug]), {"kind": "player_shop"})
    assert "Player stall" in resp.content.decode()
    resp = c.get(reverse("ledger:index", args=[club.slug]), {"kind": "purchase"})
    assert "Sold 1" not in resp.content.decode()


# --- sheet switch --------------------------------------------------------


def toggle(club, character):
    return reverse("characters:shop_toggle", args=[club.slug, character.pk])


def test_sheet_shows_switch_off_by_default(login, club, character, player):
    body = (
        login(player)
        .get(reverse("characters:detail", args=[club.slug, character.pk]))
        .content.decode()
    )
    assert "Open my stall" in body
    assert "For sale in your stall" not in body


@pytest.mark.parametrize("who", ["player", "game_master", "club_admin"])
def test_privileged_can_flip(request, login, club, character, who):
    user = request.getfixturevalue(who)
    resp = login(user).post(toggle(club, character), {"shop_open": "on"})
    assert resp.status_code == 302
    character.refresh_from_db()
    assert character.shop_open
    login(user).post(toggle(club, character), {})
    character.refresh_from_db()
    assert not character.shop_open


def test_other_player_cannot_flip_or_see(login, club, character, other_player):
    c = login(other_player)
    assert c.post(toggle(club, character), {"shop_open": "on"}).status_code == 403
    character.refresh_from_db()
    assert not character.shop_open
    url = reverse("characters:detail", args=[club.slug, character.pk])
    body = c.get(url).content.decode()
    assert "Open my stall" not in body


def test_toggle_get_405(login, club, character, player):
    assert login(player).get(toggle(club, character)).status_code == 405


def test_toggle_htmx(login, club, character, player):
    resp = login(player).post(toggle(club, character), {"shop_open": "on"}, **HX)
    assert resp.status_code == 204 and "HX-Redirect" in resp


@pytest.mark.story("U823")
def test_toggle_keeps_inventory_tab(login, club, character, player):
    url = toggle(club, character) + "?tab=inventory"
    resp = login(player).post(url, {"shop_open": "on"})
    assert resp.status_code == 302
    assert "?tab=inventory" in resp.url
    resp = login(player).post(url, {"shop_open": "on"}, **HX)
    assert resp.status_code == 204
    assert "?tab=inventory" in resp["HX-Redirect"]


def test_sheet_shows_listed_line_when_on(login, club, seller, player):
    body = (
        login(player)
        .get(reverse("characters:detail", args=[club.slug, seller.pk]))
        .content.decode()
    )
    assert "For sale in your stall" in body
    assert "1 item<" in body
    assert stall(club, seller) in body


def test_toggle_cross_club(login, club, other_club, character):
    from accounts.models import User

    user = User.objects.create_user("y@example.com", password="pw", display_name="Y")
    Membership.objects.create(user=user, club=other_club)
    url = reverse("characters:shop_toggle", args=[other_club.slug, character.pk])
    assert login(user).post(url, {"shop_open": "on"}).status_code == 404


def test_stall_heading_above_banner_and_own_alert_before_banner(login, club, seller):
    page = login(seller.owner.user).get(stall(club, seller)).content.decode()
    banner = page.index("wm-player-shop-banner")
    assert page.index("wm-page-header") < page.index("<h1") < banner
    assert page.count("<h1") == 1
    assert page.index("This is your stall.") < banner


@pytest.mark.story("U986")
def test_confirm_zero_left_marks_the_gold_unit(login, club, seller, buyer, item):
    from ledger.tests.helpers import coin_plain

    record(buyer, "adjustment", [Line(coins=-700)])
    resp = login(buyer.owner.user).get(buy_url(club, seller, item) + "?quantity=3", **HX)
    raw = resp.content.decode()
    after = raw.split('wm-buy-after">')[1].split("</span> left")[0]
    assert 'class="wm-coin-unit"' in after
    assert 'title="gold pieces"' in after
    assert coin_plain(after) == "0 gp"


# --- Sell in your stall (U1459) ------------------------------------------


def stall_item_url(club, character, item):
    return reverse("characters:stall_item", args=[club.slug, character.pk, item.pk])


@pytest.fixture
def owner_rope(character, item):
    record(character, "award", [Line(item=item, quantity=5)])
    return character


@pytest.mark.story("U1539")
def test_stall_item_form_starts_at_one_and_explains(club, login, player, owner_rope, item):
    body = login(player).get(stall_item_url(club, owner_rope, item)).content.decode()
    assert 'value="1"' in body
    assert "Your stall is your own small shop in the Town." in body
    assert "You get all of it." in body
    assert "This also opens your stall." in body
    assert (
        "You cannot sell coins, items with no value, or a container that holds something." in body
    )
    assert "Put up for sale" in body


@pytest.mark.story("U1539")
def test_stall_item_post_marks_and_opens_closed_stall(club, login, player, owner_rope, item):
    resp = login(player).post(stall_item_url(club, owner_rope, item), {"quantity": 2})
    assert resp.status_code == 302
    assert resp.url.endswith("?tab=inventory#sheet-stall")
    assert JunkMark.objects.get(character=owner_rope, item=item).quantity == 2
    owner_rope.refresh_from_db()
    assert owner_rope.shop_open is True


@pytest.mark.story("U1539")
def test_stall_item_post_htmx_says_stall_opened(club, login, player, owner_rope, item):
    resp = login(player).post(
        stall_item_url(club, owner_rope, item), {"quantity": 1}, HTTP_HX_REQUEST="true"
    )
    assert resp.status_code == 204 or resp.status_code == 200
    assert "Your stall is now open." in resp["HX-Trigger"]


@pytest.mark.story("U1539")
def test_stall_item_post_keeps_open_stall_open(club, login, player, owner_rope, item):
    owner_rope.shop_open = True
    owner_rope.save()
    resp = login(player).post(
        stall_item_url(club, owner_rope, item), {"quantity": 1}, HTTP_HX_REQUEST="true"
    )
    assert "Your stall is now open." not in resp["HX-Trigger"]
    owner_rope.refresh_from_db()
    assert owner_rope.shop_open is True


@pytest.mark.story("U1539")
def test_stall_item_refuses_more_than_available(club, login, player, owner_rope, item):
    login(player).post(stall_item_url(club, owner_rope, item), {"quantity": 6})
    assert not JunkMark.objects.filter(character=owner_rope).exists()
    owner_rope.refresh_from_db()
    assert owner_rope.shop_open is False


@pytest.mark.story("U1539")
def test_stall_item_form_keeps_existing_mark(club, login, player, owner_rope, item):
    JunkMark.objects.create(character=owner_rope, item=item, quantity=3)
    body = login(player).get(stall_item_url(club, owner_rope, item)).content.decode()
    assert 'value="3"' in body


@pytest.mark.story("U1539")
def test_stall_item_stack_form_starts_at_one(club, login, player, character, item):
    item.is_stacked = True
    item.unit_name = "foot"
    item.save()
    record(character, "award", [Line(item=item, quantity=7)])
    body = login(player).get(stall_item_url(club, character, item)).content.decode()
    assert 'value="1"' in body
    assert "Buyers pay the catalog price for the amount they buy." in body


@pytest.mark.story("U1459")
def test_stall_item_refuses_non_owner(club, login, game_master, owner_rope, item):
    resp = login(game_master).post(stall_item_url(club, owner_rope, item), {"quantity": 1})
    assert resp.status_code == 403
    assert login(game_master).get(stall_item_url(club, owner_rope, item)).status_code == 403
    assert not JunkMark.objects.filter(character=owner_rope).exists()


@pytest.mark.story("U1459")
def test_stall_item_refuses_dead_character(club, login, player, owner_rope, item):
    owner_rope.died_on = timezone.localdate()
    owner_rope.save()
    login(player).post(stall_item_url(club, owner_rope, item), {"quantity": 1})
    assert not JunkMark.objects.filter(character=owner_rope).exists()


@pytest.mark.story("U1459")
def test_stall_item_refuses_zero_value(club, login, player, owner_rope, item):
    item.value_cp = 0
    item.save()
    login(player).post(stall_item_url(club, owner_rope, item), {"quantity": 1})
    assert not JunkMark.objects.filter(character=owner_rope).exists()


@pytest.mark.story("U1459")
def test_inventory_tab_points_to_town(club, login, player, owner_rope):
    url = reverse("characters:detail", args=[club.slug, owner_rope.pk]) + "?tab=inventory"
    body = login(player).get(url).content.decode()
    assert 'id="sheet-stall"' in body
    assert "Other players find your stall in the" in body
    assert reverse("shops:index", args=[club.slug]) in body
    assert "Town</a>.</span>" in body
    assert '<span class="text-nowrap"><a href="' + reverse("shops:index", args=[club.slug]) in body


@pytest.mark.story("U1459")
def test_stall_item_owner_ids_differ_from_user_ids(club, login, item):
    """Membership ids and user ids must not be mixed up."""
    user_model = get_user_model()
    for n in range(5):
        user_model.objects.create_user(email=f"filler{n}@x.test", password="x")
    user = user_model.objects.create_user(email="drifter@x.test", password="x")
    membership = Membership.objects.create(user=user, club=club)
    hero = Character.objects.create(club=club, owner=membership, name="Drift")
    record(hero, "award", [Line(item=item, quantity=2)])
    assert hero.owner_id != user.pk
    resp = login(user).post(stall_item_url(club, hero, item), {"quantity": 1})
    assert resp.status_code == 302
    assert JunkMark.objects.filter(character=hero, item=item).exists()


@pytest.mark.story("U1533")
def test_stall_card_shows_price_of_one(login, club, seller, buyer, item):
    stacked = Item.objects.create(
        club=club, name="Arrows", value_cp=100, value_units=20, unit_name="arrows", is_stacked=True
    )
    record(seller, "award", [Line(item=stacked, quantity=40)])
    JunkMark.objects.create(character=seller, item=stacked, quantity=40)
    body = login(buyer.owner.user).get(stall(club, seller)).content.decode()
    assert "wm-stall-card" in body
    assert "1 gp per 20 arrows" in body
    assert "40 Arrows" in body
    assert 'wm-stall-card-price">1 gp</span>' in body
    assert 'wm-stall-card-price">2 gp</span>' not in body


@pytest.mark.story("U1538")
def test_inventory_tab_puts_stall_block_before_the_table(login, club, character, player):
    url = reverse("characters:detail", args=[club.slug, character.pk])
    body = login(player).get(url, {"tab": "inventory"}).content.decode()
    sentence = "Your stall: other players can buy the items you put up for sale"
    assert sentence in body
    stall_at = body.index('id="sheet-stall"')
    assert body.index('id="sheet-items"') < stall_at
    if "<table" in body[stall_at:]:
        assert stall_at < body.index("<table", stall_at)
    block = body[stall_at : body.index('id="shop-open"', stall_at) + 200]
    assert "data-wm-tooltip" not in block and "title=" not in block


@pytest.mark.story("U1538")
def test_inventory_tab_stall_sentence_for_game_master(login, club, character, club_admin):
    url = reverse("characters:detail", args=[club.slug, character.pk])
    body = login(club_admin).get(url, {"tab": "inventory"}).content.decode()
    assert "This character&#x27;s stall: other players can buy" in body or (
        "This character's stall: other players can buy" in body
    )
