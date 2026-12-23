from datetime import date

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from items.models import Item
from ledger.services import Line, record
from ledger.tests.helpers import coin_plain
from player_characters.life import mark_dead
from shops.models import Rotation, Shop, ShopStock
from tests.html_utils import strip_tokens, visible_text

pytestmark = [pytest.mark.django_db, pytest.mark.story("U263")]


def url(name, club, *args):
    return reverse(f"shops:{name}", args=[club.slug, *args])


@pytest.fixture(params=[pytest.param("", id="shelves"), pytest.param("?view=table", id="table")])
def view_url(request):
    """Like ``url``, with the query string for the shelves or the table view."""

    def _url(name, club, *args):
        return url(name, club, *args) + request.param

    return _url


@pytest.fixture
def shop(club):
    return Shop.objects.create(
        club=club, name="Lantern", keeper_name="Marta", sell_percent=100, buy_percent=50
    )


@pytest.fixture
def always_open(club, shop):
    rotation = Rotation.objects.create(club=club, name="Always", open_date=date(2000, 1, 1))
    rotation.shops.add(shop)
    return rotation


@pytest.fixture
def rope(club):
    return Item.objects.create(club=club, name="Rope", value_cp=100)


@pytest.fixture
def torch(club):
    return Item.objects.create(club=club, name="Torch", value_cp=10)


def stock_rows(shop, items_and_qtys):
    """Create ShopStock rows for several items at sell_percent=100 (price = value_cp)."""
    rows = []
    for item, qty in items_and_qtys:
        rows.append(ShopStock.objects.create(shop=shop, item=item, quantity=qty, sell_percent=100))
    return rows


# --- Balance shown for selected character, none for no character -----------


def test_detail_shows_balance(login, view_url, club, shop, always_open, character, rope):
    record(character, "award", [Line(coins=1000)])
    c = login(character.owner.user)
    stock_rows(shop, [(rope, 2)])
    body = c.get(view_url("detail", club, shop.id)).content.decode()
    assert "Balance" in body
    assert "10 gp" in body


def test_fragment_shows_balance(login, view_url, club, shop, always_open, character, rope):
    record(character, "award", [Line(coins=1000)])
    c = login(character.owner.user)
    stock_rows(shop, [(rope, 2)])
    body = coin_plain(c.get(view_url("stock_fragment", club, shop.id)).content.decode())
    assert "Balance" in body
    assert "10 gp" in body


def test_no_character_no_balance(login, view_url, club, shop, always_open, rope):
    # Log in as a user with no selected character
    from django.contrib.auth import get_user_model

    User = get_user_model()
    user = User.objects.create_user("nobody@example.com", password="pw")
    Membership.objects.create(user=user, club=club)
    c = login(user)
    stock_rows(shop, [(rope, 2)])
    body = c.get(view_url("detail", club, shop.id)).content.decode()
    assert "Balance" not in body
    body = c.get(view_url("stock_fragment", club, shop.id)).content.decode()
    assert "Balance" not in body


# --- Cue: price above coins shows "Need N more" --------------------------


def test_need_cue_when_dearer(login, view_url, club, shop, always_open, character, rope):
    record(character, "award", [Line(coins=50)])  # 50 cp available
    stock_rows(shop, [(rope, 2)])  # 100 cp price
    c = login(character.owner.user)
    raw = c.get(view_url("stock_fragment", club, shop.id)).content.decode()
    body = visible_text(coin_plain(raw))
    assert "Need 5 sp more" in body
    need = raw.split('class="wm-shop-need"')[1].split("</span>\n", 1)[0]
    assert "wm-coin-unit" in need
    assert 'data-afford="0"' in raw


def test_no_cue_when_affordable(login, view_url, club, shop, always_open, rich_character, torch):
    # rich_character has 1000 cp; torch costs 10 cp
    stock_rows(shop, [(torch, 2)])
    c = login(rich_character.owner.user)
    body = strip_tokens(c.get(view_url("stock_fragment", club, shop.id)).content.decode())
    assert "Need" not in body
    assert 'data-afford="1"' in body


def test_exactly_affordable_no_cue(login, view_url, club, shop, always_open, character, rope):
    record(character, "award", [Line(coins=100)])  # 100 cp available
    stock_rows(shop, [(rope, 2)])  # 100 cp price
    c = login(character.owner.user)
    body = strip_tokens(c.get(view_url("stock_fragment", club, shop.id)).content.decode())
    assert "Need" not in body
    assert 'data-afford="1"' in body


# --- Dead / archived character: no cue, no afford box --------------------


def test_dead_character_no_cue_no_afford(login, view_url, club, shop, always_open, character, rope):
    mark_dead(character, by=character.owner)
    record(character, "award", [Line(coins=50)])
    stock_rows(shop, [(rope, 2)])  # 100 cp
    c = login(character.owner.user)
    for name in ("detail", "stock_fragment"):
        body = strip_tokens(c.get(view_url(name, club, shop.id)).content.decode())
        assert "Need" not in body
        assert "I can afford" not in body


def test_archived_character_no_cue_no_afford(
    login, view_url, club, shop, always_open, character, rope
):
    character.archived_at = timezone.now()
    character.save()
    record(character, "award", [Line(coins=50)])
    stock_rows(shop, [(rope, 2)])  # 100 cp
    c = login(character.owner.user)
    for name in ("detail", "stock_fragment"):
        body = strip_tokens(c.get(view_url(name, club, shop.id)).content.decode())
        assert "Need" not in body
        assert "I can afford" not in body


# --- Search box: absent at 9 rows, present at 10 --------------------------


def test_search_box_absent_under_10_rows(login, view_url, club, shop, always_open, character, rope):
    items = [Item.objects.create(club=club, name=f"Item {i}", value_cp=10) for i in range(9)]
    stock_rows(shop, [(it, 1) for it in items])
    c = login(character.owner.user)
    body = c.get(view_url("detail", club, shop.id)).content.decode()
    assert 'id="shop-stock-q"' not in body


def test_search_box_present_at_10_rows(login, view_url, club, shop, always_open, character, rope):
    items = [Item.objects.create(club=club, name=f"Item {i}", value_cp=10) for i in range(10)]
    stock_rows(shop, [(it, 1) for it in items])
    c = login(character.owner.user)
    body = c.get(view_url("detail", club, shop.id)).content.decode()
    assert 'id="shop-stock-q"' in body


# --- Afford box present for living character -----------------------------


def test_afford_box_present_for_living(login, view_url, club, shop, always_open, character, rope):
    record(character, "award", [Line(coins=1000)])
    stock_rows(shop, [(rope, 1)])
    c = login(character.owner.user)
    body = c.get(view_url("detail", club, shop.id)).content.decode()
    assert "I can afford" in body


# --- Script tag in detail page, not in fragment --------------------------


def test_script_in_detail_not_fragment(login, view_url, club, shop, always_open, character, rope):
    stock_rows(shop, [(rope, 1)])
    c = login(character.owner.user)
    detail = c.get(view_url("detail", club, shop.id)).content.decode()
    fragment = c.get(view_url("stock_fragment", club, shop.id)).content.decode()
    assert "shop_stock_filter.js" in detail
    assert "shop_stock_filter.js" not in fragment


# --- After purchase: balance and cue reflect new coins -------------------


def test_after_purchase_balance_and_cue(login, view_url, club, shop, always_open, character, rope):
    record(character, "award", [Line(coins=150)])  # 150 cp available
    stock_rows(shop, [(rope, 2)])  # 100 cp price, 2 in stock
    c = login(character.owner.user)

    # Before buying: balance 1 gp 5 sp, affordable (need 0)
    body = visible_text(
        coin_plain(c.get(view_url("stock_fragment", club, shop.id)).content.decode())
    )
    assert "1 gp 5 sp" in body
    assert "Need" not in body

    # Buy one rope (100 cp) via POST to buy view
    stock = ShopStock.objects.get(shop=shop, item=rope)
    buy_url = url("buy", club, shop.id, stock.pk)
    c.post(buy_url, {"quantity": 1, "expected_price": 100})

    # After buying: balance 5 sp, rope still in stock (1 left) but now unaffordable
    body = visible_text(
        coin_plain(c.get(view_url("stock_fragment", club, shop.id)).content.decode())
    )
    assert "5 sp" in body
    assert "Need 5 sp more" in body


# --- Sold-out rows: hidden by afford filter, no cue ----------------------


def test_sold_out_row_not_affordable_no_cue(
    login, view_url, club, shop, always_open, character, rope
):
    record(character, "award", [Line(coins=1000)])  # plenty of coins
    ShopStock.objects.create(shop=shop, item=rope, quantity=0, sell_percent=100)
    c = login(character.owner.user)
    body = strip_tokens(c.get(view_url("stock_fragment", club, shop.id)).content.decode())
    assert 'data-afford="0"' in body
    assert "Need" not in body


# --- No items match message ---------------------------------------------


def test_no_items_match_when_search_nothing(
    login, view_url, club, shop, always_open, character, rope
):
    stock_rows(shop, [(rope, 2)])
    c = login(character.owner.user)
    for name in ("detail", "stock_fragment"):
        body = c.get(view_url(name, club, shop.id)).content.decode()
        assert 'class="wm-shop-no-matches"' in body
        assert "hidden" in body


def test_all_sold_out_banner(login, view_url, club, shop, always_open, character, rope):
    ShopStock.objects.create(shop=shop, item=rope, quantity=0, sell_percent=100)
    c = login(character.owner.user)
    body = visible_text(c.get(view_url("stock_fragment", club, shop.id)))
    assert "Everything here has been sold" in body
    assert "I can afford" not in body


# --- Browser test: filter at 390 px ------------------------------------


@pytest.mark.browser
@pytest.mark.django_db
def test_stock_filter_at_390px(live_server):
    """At 390 px: cues don't widen the Price column; filter survives stock swap."""
    from django.test import Client
    from django.utils import timezone
    from playwright.sync_api import sync_playwright

    from accounts.models import Club, Membership, User
    from player_characters.models import Character

    def session_id(user):
        client = Client()
        client.force_login(user)
        return client.cookies["sessionid"].value

    club = Club.objects.create(name="Demo", slug="demo-browser")
    user = User.objects.create_user("bob@example.com", password="demo-password")
    Membership.objects.create(user=user, club=club)
    character = Character.objects.create(
        club=club, owner=Membership.objects.get(user=user, club=club), name="Boris"
    )
    record(character, "award", [Line(coins=200)])

    shop = Shop.objects.create(club=club, name="General Store")
    rotation = Rotation.objects.create(club=club, name="Always", open_date=timezone.localdate())
    rotation.shops.add(shop)

    # 12 items: first 6 affordable at 200 cp, last 6 dearer (300-800 cp).
    for i in range(12):
        item = Item.objects.create(club=club, name=f"Item {i}", value_cp=100 * (i + 1))
        ShopStock.objects.create(shop=shop, item=item, quantity=1, sell_percent=100)

    sid = session_id(user)

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 390, "height": 844})
        context.add_cookies([{"name": "sessionid", "value": sid, "url": live_server.url}])
        page = context.new_page()
        console = []
        page.on("console", lambda msg: console.append(msg.text))
        try:
            page.goto(f"{live_server.url}/c/{club.slug}/shops/{shop.id}/?view=table")
            page.wait_for_load_state("networkidle")

            # Balance shows
            assert page.locator(".wm-shop-balance").is_visible()

            # Cue shows on a dearer row
            assert page.locator(".wm-shop-need").count() > 0

            # Cue is on its own line under the price (display: block)
            cue_display = page.evaluate(
                "() => {"
                "const c = document.querySelector('.wm-shop-need');"
                "return c ? getComputedStyle(c).display : '';"
                "}"
            )
            assert cue_display == "block", f"Cue display is {cue_display!r}, expected block"

            # No horizontal scroll on the table wrapper at 390 px
            scroll_ok = page.evaluate(
                "() => {"
                "const w = document.querySelector('.wm-table-scroll');"
                "return w ? w.scrollWidth <= w.clientWidth : true;"
                "}"
            )
            assert scroll_ok, "Table wrapper has inner horizontal scroll at 390 px"

            # Search for nonsense -> no-match message shows
            page.fill("#shop-stock-q", "zzznothing")
            page.wait_for_timeout(300)
            no_match = page.locator(".wm-shop-no-matches")
            assert no_match.is_visible(), "No-items-match message not shown"

            # Trigger a stock swap and check filter still applies
            page.evaluate("() => htmx.trigger(document.body, 'shopStockChanged')")
            page.wait_for_timeout(500)
            assert no_match.is_visible(), "Filter lost after stock swap"

            assert not any("CSP" in m or "unsafe-eval" in m for m in console), (
                f"Console CSP/eval errors: {console}"
            )
        finally:
            context.close()
            browser.close()


@pytest.mark.story("U964")
@pytest.mark.parametrize("name", ["detail", "stock_fragment"])
def test_server_does_not_filter_on_q_or_afford(
    login, view_url, club, shop, always_open, character, rope, torch, name
):
    stock_rows(shop, [(rope, 1), (torch, 1)])
    c = login(character.owner.user)
    sep = "&" if "?" in view_url(name, club, shop.id) else "?"
    body = c.get(view_url(name, club, shop.id) + sep + "q=zzz&afford=1").content.decode()
    rows = [ln for ln in body.splitlines() if "data-stock-row" in ln]
    assert len(rows) >= 2
    assert not any(" hidden" in ln for ln in rows)
