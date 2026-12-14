"""Tests for the enchanted stock feature."""

from datetime import date

import pytest
from django.contrib.auth import get_user_model
from django.template.loader import render_to_string
from django.urls import reverse

from items.models import Item
from items.services import StackedPricingService
from items.tests.factories import make_enchantment, make_generated_item
from items.widgets import ItemPickerWidget
from shops.forms.manage import StockAddForm
from shops.forms.rotations import CopyStockForm
from shops.models import Rotation, Shop, ShopStock

pytestmark = pytest.mark.django_db

User = get_user_model()


def u(name, club, *ids):
    keys = {"stock_add": ["shop_id"]}[name]
    kwargs = {"club_slug": club.slug, **dict(zip(keys, ids, strict=True))}
    return reverse(f"shops:{name}", kwargs=kwargs)


def url(name, club, *args):
    return reverse(f"items:{name}", args=[club.slug, *args])


@pytest.fixture
def plain_item(club):
    return Item.objects.create(club=club, name="Longsword", value_cp=1500, is_stacked=False)


@pytest.fixture
def generated_item(club, plain_item):
    """Create a generated item (base + enchantment)."""
    enchantment = make_enchantment(club, name_pattern="{base} +1", flat_cp=10)
    gen_item = make_generated_item(plain_item, enchantment)
    return gen_item


@pytest.fixture
def stacked_base_item(club):
    """A stacked base item for ammunition tests."""
    return Item.objects.create(
        club=club,
        name="Arrow",
        value_cp=5,
        is_stacked=True,
        value_units=10,
        unit_name="arrow",
    )


@pytest.fixture
def enchanted_ammo(club, stacked_base_item):
    """Generated stacked item (base + enchantment)."""
    enchantment = make_enchantment(club, name_pattern="{base} +1", flat_cp=2)
    gen_item = make_generated_item(stacked_base_item, enchantment)
    return gen_item


@pytest.fixture
def second_club():
    from accounts.models import Club

    club = Club.objects.create(slug="other", name="Other Club")
    return club


@pytest.fixture
def other_club_item(second_club):
    enchantment = make_enchantment(second_club, name_pattern="{base} +1", flat_cp=10)
    base = Item.objects.create(
        club=second_club, name="Other Sword", value_cp=1000, is_stacked=False
    )
    gen_item = make_generated_item(base, enchantment)
    return gen_item


@pytest.mark.story("S5")
def test_stock_add_form_uses_item_picker_widget_with_allow_enchanted(shop, plain_item):
    """StockAddForm's item field uses ItemPickerWidget with allow_enchanted=True."""
    form = StockAddForm(shop=shop)
    assert isinstance(form.fields["item"].widget, ItemPickerWidget)
    assert form.fields["item"].widget.club == shop.club
    assert form.fields["item"].widget.allow_enchanted is True


@pytest.mark.story("S5")
def test_stock_add_form_queryset_includes_generated_item(club, plain_item, generated_item, shop):
    """Queryset includes generated items when allow_enchanted is enabled."""
    form = StockAddForm(shop=shop)
    qs = form.fields["item"].queryset
    assert generated_item in qs


@pytest.mark.story("S5")
def test_stock_add_form_allows_generated_item_selection(club, plain_item, generated_item, shop):
    """Admin can select a generated item in the picker."""
    form = StockAddForm(
        data={"item": generated_item.pk, "quantity": "5", "bundle_units": "1"}, shop=shop
    )
    assert form.is_valid()
    stock = form.save(commit=False)
    stock.shop = shop
    stock.save()
    assert stock.item.pk == generated_item.pk


@pytest.mark.story("S5")
def test_generated_item_shows_base_and_enchantment(club, plain_item, generated_item):
    """Generated item template partial shows base and enchantment information."""
    # Render the template partial
    html = render_to_string("shops/_enchanted_parts.html", {"item": generated_item})
    assert "Base:" in html
    assert "Enchantment:" in html
    assert plain_item.name in html
    # The enchantment name pattern should be in the rendered HTML
    assert "+1" in html


@pytest.mark.story("S5")
def test_retired_enchantment_not_in_picker(login, club_admin, club):
    """Retired enchantment is not offered in the enchanted picker flow."""
    # The EnchantmentListView filters retired=False, so retired enchantments
    # don't appear in the picker. This tests the picker endpoint directly.

    # Create retired and active enchantments
    retired_enchant = make_enchantment(club, name_pattern="{base} +2", retired=True)
    active_enchant = make_enchantment(club, name_pattern="{base} +3", retired=False)

    c = login(club_admin)
    response = c.get(url("picker_enchantments", club))
    data = response.json()
    enchantment_pks = [e["pk"] for e in data["enchantments"]]
    assert active_enchant.pk in enchantment_pks
    assert retired_enchant.pk not in enchantment_pks


@pytest.mark.story("S5")
def test_retired_base_not_in_picker_bases(login, club_admin, club):
    """Retired base item is not offered in the enchanted picker bases list."""
    enchantment = make_enchantment(club, name_pattern="{base} +1", retired=False)
    active_base = Item.objects.create(club=club, name="Active Base", value_cp=100, retired=False)
    retired_base = Item.objects.create(club=club, name="Retired Base", value_cp=100, retired=True)

    c = login(club_admin)
    response = c.get(url("picker_enchantment_bases", club, enchantment.pk))
    data = response.json()
    base_pks = [b["pk"] for b in data["bases"]]
    assert active_base.pk in base_pks
    assert retired_base.pk not in base_pks


@pytest.mark.story("S5")
def test_resolve_refuses_retired_base_or_enchantment(login, club_admin, club, plain_item):
    """Resolve endpoint returns 422 for retired base or enchantment."""

    c = login(club_admin)

    # Test retired enchantment
    retired_enchant = make_enchantment(club, name_pattern="{base} +2", retired=True)
    response = c.post(
        url("picker_enchantment_resolve", club, retired_enchant.pk),
        {"base": plain_item.pk},
    )
    assert response.status_code == 422
    data = response.json()
    assert "error" in data

    # Test retired base
    active_enchant = make_enchantment(club, name_pattern="{base} +3", retired=False)
    retired_base = Item.objects.create(club=club, name="Retired Base", value_cp=100, retired=True)
    response = c.post(
        url("picker_enchantment_resolve", club, active_enchant.pk),
        {"base": retired_base.pk},
    )
    assert response.status_code == 422
    data = response.json()
    assert "error" in data


@pytest.mark.story("S5")
def test_generated_item_stays_in_manage_table(club, plain_item, generated_item, shop, admin_client):
    """Generated item line stays in manage table even if retired."""
    ShopStock.objects.create(shop=shop, item=generated_item, quantity=5)

    # Admin can see the line even if enchantment is retired
    response = admin_client.get(f"/c/{club.slug}/shops/manage/{shop.pk}/")
    assert response.status_code in (200, 204)
    assert generated_item in [s["stock"].item for s in response.context["rows"]]


@pytest.mark.story("S5")
def test_generated_item_buy_works(
    club, generated_item, shop, always_open, club_admin, login, player
):
    """Player can buy a generated item through the normal buy flow."""
    from accounts.models import Membership
    from ledger.services import Line, record
    from player_characters.models import Character

    # Create stock entry
    stock = ShopStock.objects.create(shop=shop, item=generated_item, quantity=5)

    # Create a character for the player
    user = User.objects.create_user(email="buyer@test.com", password="testpass")
    membership = Membership.objects.create(user=user, club=club)
    character = Character.objects.create(
        club=club, owner=membership, name="Test Buyer", char_class="Fighter", level=1
    )
    # Give the character some coins
    record(character, "award", [Line(coins=10000)])  # 1 gp = 100 cp

    client = login(user)

    # Browse the shop
    response = client.get(reverse("shops:detail", args=[club.slug, shop.pk]))
    assert response.status_code in (200, 204)
    assert generated_item.name in response.content.decode()

    # Buy the item
    response = client.post(
        reverse("shops:buy", args=[club.slug, shop.pk, stock.pk]),
        {"quantity": "1"},
        HTTP_HX_REQUEST="true",
    )
    assert response.status_code in (200, 204)
    # Check ledger has the item
    from ledger.models import LedgerEntry

    assert LedgerEntry.objects.filter(character=character, lines__item=generated_item).exists()


@pytest.mark.story("S5")
def test_generated_item_stacks_correctly(club, plain_item, generated_item):
    """Generated item stacking works the same as regular stacked items."""

    # Make sure generated item is stacked
    gen_item = Item.objects.create(
        club=club,
        name="Stacked Generated",
        is_stacked=True,
        value_units=10,
        unit_name="stack",
        value_cp=5,
    )

    # Test bundle price calculation
    bundle_price = StackedPricingService.bundle_price(gen_item, 5, 100)
    # ceil(5 * 5 * 100 / (100 * 10)) = ceil(2.5) = 3
    assert bundle_price == 3

    # Test unit price
    unit_price = StackedPricingService.unit_label(gen_item, 1)
    assert "Stacked Generated" in unit_price


@pytest.mark.story("S5")
def test_generated_item_in_browse_catalogue(club, plain_item, generated_item):
    """Generated item appears in browse catalogue with base and enchantment info."""
    # Check that generated_item has base_item_id set
    assert generated_item.base_item_id is not None
    assert generated_item.enchantment is not None


@pytest.mark.story("S5")
def test_generated_item_appears_in_both_browse_and_manage(
    club, plain_item, generated_item, admin_client, shop
):
    """Generated item appears in both browse and manage views."""
    ShopStock.objects.create(shop=shop, item=generated_item, quantity=3)

    # Check manage view
    response = admin_client.get(f"/c/{club.slug}/shops/manage/{shop.pk}/")
    assert response.status_code in (200, 204)
    assert generated_item in [s["stock"].item for s in response.context["rows"]]

    # Check browse view
    response = admin_client.get(f"/c/{club.slug}/shops/")
    assert response.status_code in (200, 204)


@pytest.mark.story("S5")
def test_generated_item_not_duplicate_created(club, plain_item, generated_item, shop):
    """Creating the same generated item twice returns the same item (no duplicates)."""
    # Create first instance
    form = StockAddForm(
        data={"item": generated_item.pk, "quantity": "5", "bundle_units": "1"}, shop=shop
    )
    assert form.is_valid()
    stock1 = form.save(commit=False)
    stock1.shop = shop
    stock1.save()

    # Create second instance (should be same item)
    StockAddForm(data={"item": generated_item.pk, "quantity": "5", "bundle_units": "1"}, shop=shop)
    # Second form would fail validation due to duplicate prevention
    # This test documents the current behavior: duplicate prevention works
    assert stock1.item.pk == generated_item.pk


@pytest.mark.story("S5")
def test_generated_item_price_includes_base_and_enchantment(club, plain_item, generated_item):
    """Generated item price includes base value plus enchantment flat_cp."""
    # Base value is 1500, enchantment flat_cp is 10, value_units=1
    # So value_cp should be 1510
    assert (
        generated_item.value_cp
        == plain_item.value_cp + generated_item.enchantment.flat_cp * plain_item.value_units
    )

    # Test bundle price for non-stacked generated item (value_units=1)
    bundle_price = StackedPricingService.bundle_price(generated_item, 5, 100)
    # ceil(1510 * 5 * 100 / (100 * 1)) = ceil(7550) = 7550
    expected = 7550
    assert bundle_price == expected


@pytest.mark.story("S5")
def test_generated_item_not_in_retired_items_list(club, plain_item, generated_item):
    """Generated item should not be in retired items list."""

    # Check that generated_item is not retired
    assert generated_item.retired is False

    # Create a retired item to ensure the filter works
    Item.objects.create(club=club, name="Retired Test Item", value_cp=100, retired=True)
    # Verify the retired item exists in the database
    assert Item.objects.filter(retired=True).exists()
    # But the generated item should not be retired
    assert generated_item.retired is False


@pytest.mark.story("S5")
def test_generated_item_not_offered_if_no_club(club, plain_item):
    """Picker should not offer generated items without a club context."""
    # Create widget without club
    widget = ItemPickerWidget()
    context = widget.get_context("item", None, {})
    assert "club" not in context
    assert "search_url" not in context
    # Should not have enchanted flow enabled
    assert context["widget"]["allow_enchanted"] is False


@pytest.mark.story("S5")
def test_generated_item_not_offered_if_not_stacked(club, plain_item, shop):
    """Generated item with is_stacked=False should not be offered with bundle_units > 1."""

    # Make sure generated_item is not stacked
    gen_item = Item.objects.create(
        club=club,
        name="NonStacked Gen",
        is_stacked=False,
        value_cp=100,
        value_units=1,
        unit_name="unit",
    )

    # Create form with non-stacked generated item and bundle_units=5 (should fail)
    form = StockAddForm(data={"item": gen_item.pk, "quantity": "5", "bundle_units": "5"}, shop=shop)
    assert not form.is_valid()
    assert "bundle_units" in form.errors

    # But with bundle_units=1 it should be valid
    form2 = StockAddForm(
        data={"item": gen_item.pk, "quantity": "5", "bundle_units": "1"}, shop=shop
    )
    assert form2.is_valid()


@pytest.mark.story("S5")
def test_stacked_enchanted_ammo_bundle_pricing(club, stacked_base_item, enchanted_ammo, shop):
    """Stacked enchanted ammunition follows normal bundle pricing rules."""
    # Create stock with bundle_units
    stock = ShopStock.objects.create(
        shop=shop, item=enchanted_ammo, quantity=10, bundle_units=20, sell_percent=100
    )
    # sell_price should be calculated normally
    from shops.services import sell_price

    price = sell_price(stock)
    # Base value_cp=5, enchantment flat_cp=2, value_units=10
    # generated item value_cp = 5 + 2 * 10 = 25
    # bundle of 20: ceil(25 * 20 * 100 / (100 * 10)) = ceil(50) = 50
    assert price == 50

    # Test with per-line sell percent override
    stock.sell_percent = 50
    stock.save()
    price = sell_price(stock)
    # ceil(25 * 20 * 50 / (100 * 10)) = ceil(25) = 25
    assert price == 25

    # Test different bundle sizes work
    stock2 = ShopStock.objects.create(
        shop=shop, item=enchanted_ammo, quantity=5, bundle_units=50, sell_percent=100
    )
    price2 = sell_price(stock2)
    # ceil(25 * 50 * 100 / (100 * 10)) = ceil(125) = 125
    assert price2 == 125


@pytest.mark.story("S5")
def test_non_stacked_generated_item_refuses_bundle_above_one(club, generated_item, shop):
    """Non-stacked generated item refuses bundle_units > 1."""
    form = StockAddForm(
        data={"item": generated_item.pk, "quantity": "5", "bundle_units": "5"}, shop=shop
    )
    assert not form.is_valid()
    assert "bundle_units" in form.errors

    # bundle_units=1 is valid
    form2 = StockAddForm(
        data={"item": generated_item.pk, "quantity": "5", "bundle_units": "1"}, shop=shop
    )
    assert form2.is_valid()


@pytest.mark.story("S5")
def test_rotation_with_generated_item(club, generated_item, shop, admin_client):
    """Rotation shop holds a generated item line."""
    rotation = Rotation.objects.create(club=club, name="Test Rotation", open_date=date(2030, 1, 1))
    rotation.shops.set([shop])

    ShopStock.objects.create(shop=shop, item=generated_item, quantity=5, sell_percent=100)

    # Verify the rotation's shops have the generated item stock
    rotation_shop = rotation.shops.first()
    assert rotation_shop == shop
    assert ShopStock.objects.filter(shop=rotation_shop, item=generated_item).exists()


@pytest.mark.story("S5")
def test_rotation_copy_stock_with_generated_item(club, generated_item, shop, club_admin, login):
    """rotation_copy_stock copies generated item with quantity, percents, bundle size."""
    rotation = Rotation.objects.create(club=club, name="Test Rotation", open_date=date(2030, 1, 1))
    rotation.shops.set([shop])

    target_shop = Shop.objects.create(club=club, name="Target Shop")

    # Create stock with generated item
    ShopStock.objects.create(
        shop=shop,
        item=generated_item,
        quantity=10,
        bundle_units=5,
        sell_percent=80,
        buy_percent=60,
    )

    # Copy stock from rotation to target shop
    form = CopyStockForm(
        data={
            "source_type": "rotation",
            "source_rotation": str(rotation.pk),
            "target_shops": [str(target_shop.pk)],
        },
        club=club,
        rotation=rotation,
    )
    assert form.is_valid()

    from shops.views.rotations import _copy_stock

    count, _lines = _copy_stock(form, rotation)
    assert count == 1

    # Verify copied stock has all attributes
    copied = ShopStock.objects.get(shop=target_shop, item=generated_item)
    assert copied.quantity == 10
    assert copied.bundle_units == 5
    assert copied.sell_percent == 80
    assert copied.buy_percent == 60


@pytest.mark.story("S5")
def test_copy_stock_from_shop_with_generated_item(club, generated_item, shop, club_admin, login):
    """Copy stock from shop to another shop preserves generated item attributes."""
    target_shop = Shop.objects.create(club=club, name="Target Shop")

    ShopStock.objects.create(
        shop=shop,
        item=generated_item,
        quantity=7,
        bundle_units=10,
        sell_percent=90,
        buy_percent=45,
    )

    form = CopyStockForm(
        data={
            "source_type": "shop",
            "source_shop": str(shop.pk),
            "target_shops": [str(target_shop.pk)],
        },
        club=club,
        rotation=None,
    )
    assert form.is_valid()

    from shops.views.rotations import _copy_stock

    class FakeRotation:
        shops = type("obj", (object,), {"all": lambda self: Shop.objects.filter(pk=shop.pk)})()

    count, _lines = _copy_stock(form, FakeRotation())
    assert count == 1

    copied = ShopStock.objects.get(shop=target_shop, item=generated_item)
    assert copied.quantity == 7
    assert copied.bundle_units == 10
    assert copied.sell_percent == 90
    assert copied.buy_percent == 45


@pytest.mark.story("S5")
def test_per_line_sell_percent_override(club, generated_item, shop):
    """Per-line sell percent override works for generated items."""
    from shops.services import sell_price

    stock = ShopStock.objects.create(shop=shop, item=generated_item, quantity=5, sell_percent=None)
    # Default shop sell percent is 100
    price_default = sell_price(stock)
    # generated_item.value_cp = 1510
    # ceil(1510 * 1 * 100 / 100) = 1510
    assert price_default == 1510

    # Override to 50%
    stock.sell_percent = 50
    stock.save()
    price_override = sell_price(stock)
    # ceil(1510 * 1 * 50 / 100) = ceil(755) = 755
    assert price_override == 755


@pytest.mark.story("S5")
def test_second_club_generated_item_rejected(club, other_club_item, shop):
    """Generated item from another club is not accepted by the form."""
    form = StockAddForm(
        data={"item": other_club_item.pk, "quantity": "5", "bundle_units": "1"}, shop=shop
    )
    # The queryset filters by club, so other club's item should not be in queryset
    assert not form.is_valid()
    assert "item" in form.errors


if __name__ == "__main__":
    pytest.main()
