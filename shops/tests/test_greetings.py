from datetime import date, timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from items.models import Item
from ledger.services import Line, record
from shops import greetings
from shops.models import ShopStock, ShopVisit

pytestmark = [pytest.mark.django_db, pytest.mark.story("U528")]


def detail(club, shop):
    return reverse("shops:detail", args=[club.slug, shop.pk])


def fragment(club, shop):
    return reverse("shops:greeting_fragment", args=[club.slug, shop.pk])


def greet(client, club, shop, character):
    return client.get(fragment(club, shop)).content.decode()


@pytest.fixture
def client(player, login, character, always_open):
    return login(player)


def make_return_visit(shop, character):
    visit = ShopVisit.objects.create(character=character, shop=shop)
    ShopVisit.objects.filter(pk=visit.pk).update(first_seen=timezone.now() - timedelta(days=3))


def set_lines(shop, **fields):
    for name, value in fields.items():
        setattr(shop, f"lines_{name}", value)
    shop.save()


class TestPickCase:
    def test_order(self):
        pick = greetings.pick_case
        assert pick(sold=True, low=True, returning=True) == "sale"
        assert pick(sold=False, low=True, returning=True) == "low_stock"
        assert pick(sold=False, low=False, returning=True) == "return"
        assert pick(sold=False, low=False, returning=False) == "first"


class TestCases:
    def test_first_visit(self, client, club, shop, character):
        set_lines(shop, first="Hello there")
        assert "Hello there" in client.get(detail(club, shop)).content.decode()

    def test_return_visit(self, client, club, shop, character):
        set_lines(shop, first="First", **{"return": "Welcome back"})
        make_return_visit(shop, character)
        assert 'data-case="return"' in greet(client, club, shop, character)

    def test_same_day_reload_stays_first(self, client, club, shop, character):
        client.get(detail(club, shop))
        assert 'data-case="first"' in greet(client, club, shop, character)

    def test_low_stock_beats_return(self, client, club, shop, character, item):
        ShopStock.objects.create(shop=shop, item=item, quantity=3)
        make_return_visit(shop, character)
        assert 'data-case="low_stock"' in greet(client, club, shop, character)

    def test_four_left_or_unlimited_is_not_low(self, shop, club):
        ShopStock.objects.create(
            shop=shop, item=Item.objects.create(club=club, name="A", value_cp=1), quantity=4
        )
        ShopStock.objects.create(
            shop=shop, item=Item.objects.create(club=club, name="B", value_cp=1), quantity=None
        )
        assert not greetings.is_low_stock(shop)

    def test_retired_item_is_not_low(self, shop, club):
        item = Item.objects.create(club=club, name="A", value_cp=1, retired=True)
        ShopStock.objects.create(shop=shop, item=item, quantity=1)
        assert not greetings.is_low_stock(shop)


class TestLines:
    def test_gm_lines_used(self, shop, character):
        set_lines(shop, first="One\n\n  Two  ")
        line = greetings.pick_line(shop, "first", character, date(2026, 1, 1))
        assert line in {"One", "Two"}

    @pytest.mark.parametrize("value", ["", "  \n "])
    def test_built_in_when_empty(self, shop, character, value):
        set_lines(shop, first=value)
        lines = {
            greetings.pick_line(shop, "first", character, date(2026, 1, 1) + timedelta(days=n))
            for n in range(60)
        }
        assert lines <= {ln.replace("{keeper}", "Marta") for ln in greetings.BUILT_IN["first"]}
        assert any("Marta" in ln for ln in lines)

    def test_stable_in_a_day_and_seeded_by_date(self, shop, character):
        set_lines(shop, first="\n".join(f"Line {n}" for n in range(30)))
        day = date(2026, 1, 1)
        first = greetings.pick_line(shop, "first", character, day)
        assert first == greetings.pick_line(shop, "first", character, day)
        others = {
            greetings.pick_line(shop, "first", character, day + timedelta(days=n))
            for n in range(1, 20)
        }
        assert others - {first}

    def test_custom_text_is_escaped_and_keeper_replaced(self, client, club, shop, character):
        shop.keeper_name = "Marta"
        set_lines(shop, first="<b>{keeper}</b> {x}")
        body = greet(client, club, shop, character)
        assert "&lt;b&gt;Marta&lt;/b&gt; {x}" in body


class TestSaleFlag:
    def test_buy_sets_flag_and_fragment_consumes(
        self, client, club, shop, stock, rich_character, player
    ):
        set_lines(shop, sale="Thanks a lot")
        url = reverse("shops:buy", args=[club.slug, shop.pk, stock.pk])
        client.post(url, {"character": rich_character.pk, "quantity": 1})
        assert client.session[greetings.sale_key(shop, rich_character)] is True
        assert "Thanks a lot" in greet(client, club, shop, rich_character)
        assert greetings.sale_key(shop, rich_character) not in client.session
        assert 'data-case="sale"' not in greet(client, club, shop, rich_character)

    def test_sell_sets_flag(self, client, club, shop, character, item):
        record(character, "award", [Line(item=item, quantity=3)])
        url = reverse("shops:sell_item", args=[club.slug, shop.pk, item.pk])
        client.post(
            url,
            {"character": character.pk, "quantity": 1, "confirmed": "1"},
            HTTP_HX_REQUEST="true",
        )
        assert client.session[greetings.sale_key(shop, character)] is True

    def test_htmx_detail_get_keeps_flag(self, client, club, shop, character):
        session = client.session
        session[greetings.sale_key(shop, character)] = True
        session.save()
        client.get(detail(club, shop), HTTP_HX_REQUEST="true")
        assert client.session[greetings.sale_key(shop, character)] is True
        client.get(detail(club, shop))
        assert greetings.sale_key(shop, character) not in client.session


class TestVisit:
    def test_full_page_records_and_updates(self, client, club, shop, character):
        client.get(detail(club, shop))
        visit = ShopVisit.objects.get(character=character, shop=shop)
        before = visit.last_seen
        client.get(detail(club, shop))
        visit.refresh_from_db()
        assert visit.last_seen >= before
        assert ShopVisit.objects.count() == 1

    def test_no_character_records_nothing(self, club, shop, always_open, game_master, login):
        page = login(game_master).get(detail(club, shop))
        assert page.status_code == 200
        assert 'data-case="first"' in page.content.decode()
        assert not ShopVisit.objects.exists()


class TestScopeAndPage:
    def test_other_club_fragment_404(self, client, club, other_shop):
        assert client.get(fragment(club, other_shop)).status_code == 404

    def test_player_stall_has_no_greeting(self, client, club, character):
        url = reverse("shops:player_shop", args=[club.slug, character.pk])
        assert "wm-shop-greeting" not in client.get(url).content.decode()

    def test_page_wiring(self, client, club, shop):
        body = client.get(detail(club, shop)).content.decode()
        assert 'aria-live="polite"' in body
        assert 'hx-trigger="shopStockChanged from:body"' in body
        assert "wm-shop-greeting-bubble" in body

    def test_no_edit_lines_link(
        self, club, shop, always_open, character, player, game_master, club_admin, site_admin, login
    ):
        lines = reverse("shops:shop_lines", args=[club.slug, shop.pk])
        for user in (player, game_master, club_admin, site_admin):
            body = login(user).get(detail(club, shop)).content.decode()
            assert f'href="{lines}"' not in body
            assert "Edit lines" not in body

    @pytest.mark.parametrize(
        ("name", "text", "shown"),
        [
            ("Marta", "Hi. {keeper} waits.", "Hi. Marta waits."),
            ("", "Hi. {keeper} waits.", "Hi. the shopkeeper waits."),
            ("Marta", "{x} {0} {", "{x} {0} {"),
            ("Marta", "<b>{keeper}</b>", "&lt;b&gt;Marta&lt;/b&gt;"),
        ],
    )
    def test_custom_line_keeper(self, club, shop, client, name, text, shown):
        shop.keeper_name = name
        shop.lines_first = text
        shop.lines_return = text
        shop.save()
        assert shown in client.get(detail(club, shop)).content.decode()
