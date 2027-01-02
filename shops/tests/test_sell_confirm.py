import pytest
from django.contrib.messages import get_messages
from django.urls import reverse

from ledger.models import LedgerEntry
from ledger.services import Line, available_coins, record
from ledger.templatetags.coins import coins
from player_characters.junk import set_junk
from player_characters.models import JunkMark


@pytest.fixture
def loot(character, item):
    record(character, "award", [Line(item=item, quantity=3)])
    return item


def url(club, shop, item):
    return reverse("shops:sell_item", args=[club.slug, shop.id, item.id])


def post(client, club, shop, character, item, quantity, **extra):
    data = {"character": character.id, "quantity": quantity, **extra}
    return client.post(url(club, shop, item), data)


def assert_sale_balance(response, before, after):
    body = response.content.decode()
    assert f"<dt>Coins before</dt><dd>{coins(before)}</dd>" in body
    assert f"<dt>Coins after</dt><dd>{coins(after)}</dd>" in body
    assert "not enough coins" not in body


def sales():
    return LedgerEntry.objects.filter(kind="sale").count()


@pytest.mark.story("U58")
def test_non_junk_asks_to_confirm(club, player, login, character, shop, always_open, loot):
    r = post(login(player), club, shop, character, loot, 1)
    assert r.status_code == 200
    assert "is not marked as junk. If you sell it, the shop still pays" in r.content.decode()
    assert sales() == 0


@pytest.mark.story("U58")
def test_htmx_confirm_is_modal(club, player, login, character, shop, always_open, loot):
    c = login(player)
    r = c.post(
        url(club, shop, loot),
        {"character": character.id, "quantity": 1},
        HTTP_HX_REQUEST="true",
    )
    assert r.status_code == 200
    assert b"modal-header" in r.content
    assert "HX-Request" in r["Vary"]
    assert sales() == 0


@pytest.mark.story("U58")
def test_confirmed_sells(club, player, login, character, shop, always_open, loot):
    r = post(login(player), club, shop, character, loot, 1, confirmed="1")
    assert r.status_code == 302
    assert sales() == 1


@pytest.mark.story("U58")
def test_confirmed_htmx(club, player, login, character, shop, always_open, loot):
    r = login(player).post(
        url(club, shop, loot),
        {"character": character.id, "quantity": 1, "confirmed": "1"},
        HTTP_HX_REQUEST="true",
        HTTP_HX_TARGET="#your-inventory",
    )
    assert r.status_code == 200
    assert b'id="your-inventory"' in r.content
    assert sales() == 1


@pytest.mark.story("U58")
def test_junk_within_quantity_sells_straight(
    club, player, login, character, shop, always_open, loot
):
    set_junk(character, loot, 2, player)
    r = post(login(player), club, shop, character, loot, 2)
    assert r.status_code == 302
    assert sales() == 1
    assert not JunkMark.objects.filter(character=character).exists()


@pytest.mark.story("U58")
def test_junk_partial_lowers_mark(club, player, login, character, shop, always_open, loot):
    set_junk(character, loot, 2, player)
    post(login(player), club, shop, character, loot, 1)
    assert JunkMark.objects.get(character=character).quantity == 1


@pytest.mark.story("U58")
def test_over_junk_quantity_confirms(club, player, login, character, shop, always_open, loot):
    set_junk(character, loot, 2, player)
    r = post(login(player), club, shop, character, loot, 3)
    assert r.status_code == 200
    assert b"Only 2 of these are marked as junk. All 3 sell at" in r.content
    assert sales() == 0


@pytest.mark.story("U58")
def test_cancel_goes_back_and_sells_nothing(
    club, player, login, character, shop, always_open, loot
):
    c = login(player)
    r = post(c, club, shop, character, loot, 1)
    back = reverse("shops:detail", args=[club.slug, shop.id])
    assert f'href="{back}">Cancel' in r.content.decode()
    assert c.get(back).status_code == 200
    assert sales() == 0


@pytest.mark.story("U58")
def test_over_available_errors(club, player, login, character, shop, always_open, loot):
    r = post(login(player), club, shop, character, loot, 9)
    assert r.status_code == 302
    assert "Not enough Rope available to sell." in [str(m) for m in get_messages(r.wsgi_request)]
    assert sales() == 0


@pytest.mark.story("U45")
def test_htmx_get_opens_inline_sell_modal(club, player, login, character, shop, always_open, loot):
    c = login(player)
    r = c.get(url(club, shop, loot), {"quantity": "1"}, HTTP_HX_REQUEST="true")
    assert r.status_code == 200
    assert b"modal-header" in r.content
    assert loot.name.encode() in r.content
    assert b'name="quantity"' in r.content
    assert_sale_balance(r, before=0, after=50)
    assert b"Sell as " + character.name.encode() in r.content
    assert sales() == 0


@pytest.mark.story("U45")
def test_htmx_get_updates_summary_on_quantity(
    club, player, login, character, shop, always_open, loot
):
    c = login(player)
    r1 = c.get(url(club, shop, loot), {"quantity": "1"}, HTTP_HX_REQUEST="true")
    assert r1.status_code == 200
    assert_sale_balance(r1, before=0, after=50)
    r2 = c.get(url(club, shop, loot), {"quantity": "2"}, HTTP_HX_REQUEST="true")
    assert r2.status_code == 200
    assert_sale_balance(r2, before=0, after=100)
    assert sales() == 0

    result = post(c, club, shop, character, loot, 2, confirmed="1")
    assert result.status_code == 302
    assert available_coins(character) == r2.context["after"]


@pytest.mark.story("U45")
@pytest.mark.parametrize("htmx", [False, True])
def test_sell_confirmation_adds_proceeds_to_existing_coins(
    club, player, login, rich_character, shop, always_open, loot, htmx
):
    response = login(player).post(
        url(club, shop, loot),
        {"character": rich_character.id, "quantity": 2},
        HTTP_HX_REQUEST="true" if htmx else "false",
    )
    assert response.status_code == 200
    assert_sale_balance(response, before=1000, after=1100)
    assert sales() == 0


@pytest.mark.story("U2522")
def test_sell_modal_has_one_quantity(club, player, login, character, shop, always_open, loot):
    set_junk(character, loot, 1, player)
    response = login(player).get(url(club, shop, loot), {"quantity": 3}, HTTP_HX_REQUEST="true")
    assert response.status_code == 200
    assert response.content.count(b'name="quantity"') == 1
    assert b'type="number" name="quantity"' in response.content
    assert response.content.count(b"<dt>Total</dt>") == 1
    assert b"Only 1 of these is marked as junk. All 3 sell at" in response.content
    assert_sale_balance(response, before=0, after=150)


@pytest.mark.story("U2522")
@pytest.mark.parametrize("quantity", ["", "0", "4", "abc"])
def test_invalid_modal_sale_keeps_error_in_window(
    club, player, login, character, shop, always_open, loot, quantity
):
    response = login(player).post(
        url(club, shop, loot),
        {"quantity": quantity, "confirmed": "1"},
        HTTP_HX_REQUEST="true",
    )
    assert response.status_code == 200
    assert b'id="sell-summary"' in response.content
    assert response.context["form"].errors["quantity"][0].encode() in response.content
    assert b'type="submit" disabled' in response.content
    assert sales() == 0
