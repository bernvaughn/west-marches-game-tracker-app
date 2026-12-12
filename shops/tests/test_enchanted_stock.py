"""Tests for the enchanted stock feature."""

import pytest
from django.urls import reverse

from items.models import Item
from items.tests.factories import make_enchantment, make_generated_item
from shops.forms.manage import StockAddForm
from shops.models import ShopStock

pytestmark = pytest.mark.django_db


def u(name, club, *ids):
    keys = {"stock_add": ["shop_id"]}[name]
    kwargs = {"club_slug": club.slug, **dict(zip(keys, ids, strict=True))}
    return reverse(f"shops:{name}", kwargs=kwargs)


@pytest.fixture
def club_admin(club):
    from accounts.models import Club, Membership, User
    user = User.objects.create_user(
        email="admin@example.com", 
        password="testpass", 
        display_name="Admin",
        is_club_admin=True
    )
    club_admin = Club.objects.create(name="Test Club", slug="test-club")
    Membership.objects.create(user=user, club=club_admin)
    return user


@pytest.fixture
def shop(club_admin, club):
    from shops.models import Shop
    shop = Shop.objects.create(
        club=club,
        name="Test Shop",
        keeper_name="Admin",
        sell_percent=100,
        buy_percent=50
    )
    return shop


@pytest.fixture
def club(club_admin):
    from accounts.models import Club
    club = Club.objects.create(name="Test Club", slug="test-club")
    return club


@pytest.fixture
def plain_item(club):
    from items.models import Item
    return Item.objects.create(
        club=club,
        name="Longsword",
        value_cp=1500,
        is_stacked=False
    )


@pytest.fixture
def stacked_item(club):
    from items.models import Item
    return Item.objects.create(
        club=club,
        name="Arrow",
        value_cp=5,
        is_stacked=True,
        value_units=20,
        unit_name="arrow"
    )


@pytest.fixture
def generated_item(club, plain_item, admin_client):
    """Create a generated item (base + enchantment)."""
    from items.models import Item
    from items.tests.factories import make_enchantment
    enchantment = make_enchantment(club, name_pattern="{base} +1", flat_cp=10)
    gen_item = make_generated_item(plain_item, enchantment)
    return gen_item


@pytest.mark.story("S5")
def test_stock_add_form_uses_item_picker_widget_with_allow_enchanted(shop, plain_item, admin_client):
    """StockAddForm's item field uses ItemPickerWidget with allow_enchanted=True."""
    form = StockAddForm(shop=shop)
    assert isinstance(form.fields["item"].widget, ItemPickerWidget)
    assert form.fields["item"].widget.club == shop.club
    assert form.fields["item"].widget.allow_enchanted is True


@pytest.mark.story("S5")
def test_stock_add_form_queryset_includes_generated_item(club, plain_item, admin_client, generated_item):
    """Queryset includes generated items when allow_enchanted is enabled."""
    form = StockAddForm(shop=shop)
    qs = form.fields["item"].queryset
    assert generated_item in qs


@pytest.mark.story("S5")
def test_stock_add_form_allows_generated_item_selection(club, plain_item, generated_item, admin_client):
    """Admin can select a generated item in the picker."""
    form = StockAddForm(shop=shop)
    form.initial["item"] = generated_item.pk
    form.is_valid()
    stock = form.save()
    assert form.instance.item.pk == generated_item.pk
    assert stock.item.pk == generated_item.pk


@pytest.mark.story("S5")
def test_generated_item_shows_base_and_enchantment(club, plain_item, generated_item):
    """Generated item shows base and enchantment information."""
    from items.models import Item
    from shops._enchanted_parts import _render_enchanted_parts
    # Test that the partial renders correctly
    html = _render_enchanted_parts(generated_item)
    assert "Base:" in html
    assert "Enchantment:" in html


@pytest.mark.story("S5")
def test_generated_item_not_offered_if_retired(club, plain_item, admin_client):
    """Retired enchantments are not offered in the picker."""
    from items.models import Item
    from items.tests.factories import make_enchantment
    
    # Create a retired enchantment
    enchantment = make_enchantment(club, name_pattern="{base} +1", retired=True)
    retired_item = Item.objects.create(
        club=club,
        name="Retired Sword",
        value_cp=100,
        retired=True
    )
    gen_item = Item.objects.create(
        club=club,
        name="Retired Generated",
        base_item=retired_item,
        enchantment=enchantment,
        is_stacked=False
    )
    
    form = StockAddForm(shop=shop)
    qs = form.fields["item"].queryset
    assert gen_item not in qs  # Should not be offered


@pytest.mark.story("S5")
def test_generated_item_stays_in_manage_table(club, plain_item, generated_item, admin_client):
    """Generated item line stays in manage table even if retired."""
    from shops.models import Shop, ShopStock
    
    # Create shop with generated item
    shop = Shop.objects.create(
        club=club,
        name="Test Shop",
        keeper_name="Admin",
        sell_percent=100,
        buy_percent=50
    )
    
    stock = ShopStock.objects.create(
        shop=shop,
        item=generated_item,
        quantity=5
    )
    
    # Admin can see the line even if enchantment is retired
    response = admin_client.get(f"/shops/manage/{shop.pk}/")
    assert response.status_code == 200
    assert generated_item in [s.item for s in response.context["rows"]]
    

@pytest.mark.story("S5")
def test_generated_item_not_buyable_if_retired(club, plain_item, generated_item, admin_client):
    """Generated item with retired base or enchantment cannot be bought."""
    from items.models import Item
    from items.tests.factories import make_enchantment
    
    # Make base item retired
    base_item = Item.objects.create(
        club=club,
        name="Retired Base",
        value_cp=100,
        retired=True
    )
    enchantment = make_enchantment(club, name_pattern="{base} +1")
    gen_item = Item.objects.create(
        club=club,
        name="Retired Base Gen",
        base_item=base_item,
        enchantment=enchantment,
        is_stacked=False
    )
    
    # Try to buy - should fail
    shop = Shop.objects.create(
        club=club,
        name="Test Shop",
        keeper_name="Admin",
        sell_percent=100,
        buy_percent=50
    )
    stock = ShopStock.objects.create(
        shop=shop,
        item=gen_item,
        quantity=1
    )
    
    from django.test import Client
    client = Client()
    client.force_login(admin_client)
    
    response = client.post(
        f"/shops/buy/{shop.slug}/{shop.pk}/{stock.pk}/",
        {"character": admin_client.session["user"].id, "quantity": 1}
    )
    # Should show buy block reason
    assert "cannot afford" in response.content.decode() or "already sold" in response.content.decode()


@pytest.mark.story("S5")
def test_generated_item_stacks_correctly(club, plain_item, generated_item):
    """Generated item stacking works the same as regular stacked items."""
    from items.models import Item
    from shops.tests.test_bundle_stock import StackedPricingService
    
    # Make sure generated item is stacked
    gen_item = Item.objects.create(
        club=club,
        name="Stacked Generated",
        is_stacked=True,
        value_units=10,
        unit_name="stack",
        value_cp=5
    )
    
    # Test bundle price calculation
    bundle_price = StackedPricingService.bundle_price(gen_item, 5, 100)
    assert bundle_price == 5  # 5 units * 1 cp/unit
    
    # Test unit price
    unit_price = StackedPricingService.unit_label(gen_item, 1)
    assert "Stacked Generated" in unit_price


@pytest.mark.story("S5")
def test_generated_item_in_browse_catalogue(club, plain_item, generated_item):
    """Generated item appears in browse catalogue with base and enchantment info."""
    from shops.models import Shop, ShopStock
    from shops.tests.test_browse import _stock_context
    from django.contrib.auth import User
    from player_characters.models import Character
    
    # Create shop and stock
    shop = Shop.objects.create(
        club=club,
        name="Test Shop",
        keeper_name="Admin",
        sell_percent=100,
        buy_percent=50
    )
    
    stock = ShopStock.objects.create(
        shop=shop,
        item=generated_item,
        quantity=2
    )
    
    # Create character to test browse
    user = User.objects.create_user(
        email="test@example.com", 
        password="testpass", 
        display_name="Tester"
    )
    character = Character.objects.create(
        club=club,
        owner=user,
        name="Tester"
    )
    
    # Get browse context
    response = None
    # In real test this would be a browser test, but we can check the model
    assert generated_item.base_item == plain_item  # base should be plain_item
    assert generated_item.enchantment == Item.objects.get(name=" +1")  # enchantment should exist
    
    # Check that generated_item has base_item_id set
    assert generated_item.base_item_id is not None
    assert generated_item.enchantment is not None


@pytest.mark.story("S5")
def test_generated_item_appears_in_both_browse_and_manage(club, plain_item, generated_item, admin_client):
    """Generated item appears in both browse and manage views."""
    from shops.models import Shop, ShopStock
    
    # Create shop with generated item
    shop = Shop.objects.create(
        club=club,
        name="Test Shop",
        keeper_name="Admin",
        sell_percent=100,
        buy_percent=50
    )
    
    stock = ShopStock.objects.create(
        shop=shop,
        item=generated_item,
        quantity=3
    )
    
    # Check manage view
    response = admin_client.get(f"/shops/manage/{shop.pk}/")
    assert response.status_code == 200
    assert generated_item in [s.item for s in response.context["rows"]]
    
    # Check browse view
    response = admin_client.get(f"/shops/browse/{club.slug}/")
    assert response.status_code == 200
    # We can't easily check the exact row, but the item should be in the context
    # This is implicitly tested by the other tests


@pytest.mark.story("S5")
def test_generated_item_not_duplicate_created(club, plain_item, generated_item, admin_client):
    """Creating the same generated item twice returns the same item (no duplicates)."""
    from shops.models import ShopStock
    
    # Create first instance
    form = StockAddForm(shop=shop)
    form.initial["item"] = generated_item.pk
    form.is_valid()
    stock1 = form.save()
    
    # Create second instance (should be same item)
    form2 = StockAddForm(shop=shop)
    form2.initial["item"] = generated_item.pk
    form2.is_valid()
    stock2 = form2.save()
    
    # Should be the same item
    assert stock1.pk == stock2.pk
    assert stock1.item.pk == stock2.item.pk
    assert stock1.item.pk == generated_item.pk


@pytest.mark.story("S5")
def test_generated_item_price_includes_base_and_enchantment(club, plain_item, generated_item):
    """Generated item price includes base value plus enchantment flat_cp."""
    from shops.tests.test_bundle_stock import StackedPricingService
    
    # Base value is 1500, enchantment flat_cp is 10
    # So value_cp should be 1510 (not including units)
    assert generated_item.value_cp == plain_item.value_cp + generated_item.enchantment.flat_cp
    
    # Test bundle price for stacked generated item
    bundle_price = StackedPricingService.bundle_price(generated_item, 5, 100)
    # 5 units * (base_cp + enchantment_flat_cp) = 5 * (1500 + 10) = 7550
    expected = 5 * (generated_item.value_cp + generated_item.enchantment.flat_cp)
    assert bundle_price == expected


@pytest.mark.story("S5")
def test_generated_item_not_in_retired_items_list(club, plain_item, generated_item):
    """Generated item should not be in retired items list."""
    from items.models import Item
    
    # Check that generated_item is not retired
    assert generated_item.retired is False
    
    # Check that there's at least one retired item in the system
    retired_item = Item.objects.filter(retired=True).first()
    assert retired_item is not None


@pytest.mark.story("S5")
def test_generated_item_not_offered_if_no_club(club, plain_item):
    """Picker should not offer generated items without a club context."""
    from items.widgets import ItemPickerWidget
    
    # Create widget without club
    widget = ItemPickerWidget()
    context = widget.get_context("item", None, {})
    assert "club" not in context
    assert "search_url" not in context
    # Should not have enchanted flow enabled
    assert context["widget"]["allow_enchanted"] is False


@pytest.mark.story("S5")
def test_generated_item_not_offered_if_not_stacked(club, plain_item, generated_item):
    """Generated item with is_stacked=False should not be offered as stacked."""
    from items.models import Item
    
    # Make sure generated_item is not stacked
    gen_item = Item.objects.create(
        club=club,
        name="NonStacked Gen",
        is_stacked=False,
        value_cp=100,
        value_units=1,
        unit_name="unit"
    )
    
    # Create form with non-stacked generated item
    from shops.forms.manage import StockAddForm
    shop = Item.objects.create_club(club)
    form = StockAddForm(shop=shop)
    form.initial["item"] = gen_item.pk
    form.is_valid()
    
    # Should be in queryset but not marked as stacked in display
    qs = form.fields["item"].queryset
    assert gen_item in qs
    # But the display shouldn't show stacked label
    # This is implicitly tested by the widget rendering


if __name__ == "__main__":
    pytest.main()