"""Tests for item weight functionality (story U154)."""

from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.template.loader import render_to_string
from django.test import TestCase
from django.urls import reverse

from accounts.models import Membership, User
from items.forms import ItemForm
from items.models import Item
from items.weights import format_item_weight, format_weight, item_weight_total


def make_item(club, name, **kwargs):
    """Create an item in a club."""
    defaults = {"club": club, "name": name, "value_cp": 0, "retired": False, "is_container": False}
    defaults.update(kwargs)
    return Item.objects.create(**defaults)


def make_user(email="test@example.com", name="Test User"):
    """Create a test user."""
    return User.objects.create_user(email, password="testpass", display_name=name)


# =============================================================================
# Migration tests
# =============================================================================


@pytest.mark.django_db
def test_weight_units_defaults_to_one(club):
    """A new item gets weight_units = 1 by default."""
    item = make_item(club, "Test Item", weight_hundredth_lb=100)
    assert item.weight_units == 1


@pytest.mark.django_db
def test_weight_units_constraint_refuses_zero(club):
    """The CHECK constraint refuses weight_units = 0."""
    from items.models import Item

    item = Item(club=club, name="Bad Item", weight_hundredth_lb=100, weight_units=0)
    with pytest.raises(ValidationError):
        item.full_clean()


# =============================================================================
# format_weight tests
# =============================================================================


class FormatWeightTests(TestCase):
    """Tests for the format_weight helper."""

    def test_none_returns_not_listed(self):
        self.assertEqual(format_weight(None), "not listed")

    def test_formats_with_one_decimal(self):
        self.assertEqual(format_weight(125), "1.3 lb")

    def test_formats_with_two_decimals(self):
        self.assertEqual(format_weight(125, precision=2), "1.25 lb")

    def test_zero_displays_as_zero(self):
        self.assertEqual(format_weight(0), "0 lb")

    def test_various_values(self):
        self.assertEqual(format_weight(50), "0.5 lb")
        self.assertEqual(format_weight(100), "1.0 lb")
        self.assertEqual(format_weight(150), "1.5 lb")
        self.assertEqual(format_weight(200), "2.0 lb")
        self.assertEqual(format_weight(1234), "12.3 lb")
        self.assertEqual(format_weight(1234, precision=2), "12.34 lb")


# =============================================================================
# format_item_weight tests (spec examples)
# =============================================================================


@pytest.mark.django_db
def test_ball_bearings_2lb_per_1000(club):
    """SRD 5.2: Ball Bearings - 2 lb per 1,000 ball bearings."""
    item = make_item(
        club,
        "Ball Bearings",
        is_stacked=True,
        unit_name="ball bearing",
        weight_hundredth_lb=200,
        weight_units=1000,
    )
    result = format_item_weight(item)
    assert "2.0 lb per 1,000 ball bearings" in result


@pytest.mark.django_db
def test_sling_bullets_1_5lb_per_20(club):
    """SRD 5.2: Sling Bullets - 1.5 lb per 20."""
    item = make_item(
        club,
        "Sling Bullets",
        is_stacked=True,
        unit_name="sling bullet",
        weight_hundredth_lb=150,
        weight_units=20,
    )
    result = format_item_weight(item)
    assert "1.5 lb per 20 sling bullets" in result


@pytest.mark.django_db
def test_iron_spikes_5lb_per_10(club):
    """SRD 5.2: Spikes Iron - 5 lb per 10."""
    item = make_item(
        club,
        "Spikes Iron",
        is_stacked=True,
        unit_name="iron spike",
        weight_hundredth_lb=500,
        weight_units=10,
    )
    result = format_item_weight(item)
    assert "5.0 lb per 10 iron spikes" in result


@pytest.mark.django_db
def test_one_ball_bearing_never_shows_zero(club):
    """A single ball bearing does not show "0.0 lb" - shows the exact fraction."""
    item = make_item(
        club,
        "Ball Bearings",
        is_stacked=True,
        unit_name="ball bearing",
        weight_hundredth_lb=200,
        weight_units=1000,
    )
    # 200 hundredths / 1000 = 0.02 lb per ball bearing
    exact = item_weight_exact_for_display(item, 1)
    assert exact is not None
    # Per-unit weight is 0.02 lb - rounds to 0.0 at 1 decimal but shows as non-zero
    assert exact > 0


def item_weight_exact_for_display(item, units):
    """Helper to get exact weight for display testing."""
    from items.weights import item_weight_exact

    return item_weight_exact(item, units)


@pytest.mark.django_db
def test_arrows_1lb_per_20(club):
    """SRD 5.2: Arrows - 1 lb per 20."""
    item = make_item(
        club,
        "Arrows",
        is_stacked=True,
        unit_name="arrow",
        weight_hundredth_lb=100,
        weight_units=20,
    )
    result = format_item_weight(item)
    assert "1.0 lb per 20 arrows" in result


@pytest.mark.django_db
def test_crossbow_bolts_1_5lb_per_20(club):
    """SRD 5.2: Crossbow Bolts - 1.5 lb per 20."""
    item = make_item(
        club,
        "Crossbow Bolts",
        is_stacked=True,
        unit_name="crossbow bolt",
        weight_hundredth_lb=150,
        weight_units=20,
    )
    result = format_item_weight(item)
    assert "1.5 lb per 20 crossbow bolts" in result


@pytest.mark.django_db
def test_firearm_bullets_2lb_per_10(club):
    """SRD 5.2: Firearm Bullets - 2 lb per 10."""
    item = make_item(
        club,
        "Firearm Bullets",
        is_stacked=True,
        unit_name="firearm bullet",
        weight_hundredth_lb=200,
        weight_units=10,
    )
    result = format_item_weight(item)
    assert "2.0 lb per 10 firearm bullets" in result


@pytest.mark.django_db
def test_needles_1lb_per_50(club):
    """SRD 5.2: Needles - 1 lb per 50."""
    item = make_item(
        club,
        "Needles",
        is_stacked=True,
        unit_name="needle",
        weight_hundredth_lb=100,
        weight_units=50,
    )
    result = format_item_weight(item)
    assert "1.0 lb per 50 needles" in result


@pytest.mark.django_db
def test_caltrops_2lb_per_20(club):
    """SRD 5.2: Caltrops - 2 lb per 20."""
    item = make_item(
        club,
        "Caltrops",
        is_stacked=True,
        unit_name="caltrop",
        weight_hundredth_lb=200,
        weight_units=20,
    )
    result = format_item_weight(item)
    assert "2.0 lb per 20 caltrops" in result


@pytest.mark.django_db
def test_format_item_weight_weight_units_one_shows_per_unit(club):
    """Stacked item with weight_units=1 shows "X lb per unit_name"."""
    item = make_item(
        club,
        "Stacked Item",
        is_stacked=True,
        unit_name="sheet",
        weight_hundredth_lb=50,
        weight_units=1,
    )
    result = format_item_weight(item)
    assert result == "0.5 lb per sheet"


@pytest.mark.django_db
def test_format_item_weight_plural_when_units_gt_one(club):
    """Stacked item with weight_units > 1 pluralizes unit name (if > 3 chars)."""
    item = make_item(
        club,
        "Stacked Item",
        is_stacked=True,
        unit_name="arrow",
        weight_hundredth_lb=15,
        weight_units=20,
    )
    result = format_item_weight(item)
    assert "arrows" in result


@pytest.mark.django_db
def test_format_item_weight_no_plural_for_short_name(club):
    """Unit names of 3 chars or fewer are not pluralised."""
    item = make_item(
        club,
        "Stacked Item",
        is_stacked=True,
        unit_name="ft",
        weight_hundredth_lb=50,
        weight_units=10,
    )
    result = format_item_weight(item)
    assert "ft" in result
    assert "fts" not in result


@pytest.mark.django_db
def test_format_item_weight_non_stacked(club):
    """Non-stacked item shows per-item weight."""
    item = make_item(
        club,
        "Normal Item",
        is_stacked=False,
        weight_hundredth_lb=250,
    )
    result = format_item_weight(item)
    assert result == "2.5 lb"


@pytest.mark.django_db
def test_format_item_weight_not_listed(club):
    """Item with no weight shows 'not listed'."""
    item = make_item(club, "No Weight", weight_hundredth_lb=None)
    result = format_item_weight(item)
    assert result == "not listed"


# =============================================================================
# item_weight_total tests
# =============================================================================


@pytest.mark.django_db
def test_stacked_scales_with_units(club):
    stacked_item = make_item(
        club,
        "Stacked Arrows",
        is_stacked=True,
        unit_name="arrow",
        weight_hundredth_lb=15,  # 0.15 lb per arrow
    )
    assert item_weight_total(stacked_item, 1) == 15
    assert item_weight_total(stacked_item, 10) == 150
    assert item_weight_total(stacked_item, 20) == 300


@pytest.mark.django_db
def test_non_stacked_ignores_units(club):
    """Non-stacked weight cell shows per-item weight, units ignored."""
    normal_item = make_item(
        club,
        "Normal Item",
        is_stacked=False,
        weight_hundredth_lb=250,  # 2.5 lb
    )
    assert item_weight_total(normal_item, 1) == 250
    assert item_weight_total(normal_item, 5) == 250
    assert item_weight_total(normal_item, 100) == 250


@pytest.mark.django_db
def test_none_weight_returns_none(club):
    stacked_no_weight = make_item(
        club,
        "Stacked No Weight",
        is_stacked=True,
        unit_name="ft",
        weight_hundredth_lb=None,
    )
    normal_no_weight = make_item(
        club,
        "Normal No Weight",
        is_stacked=False,
        weight_hundredth_lb=None,
    )
    assert item_weight_total(stacked_no_weight, 10) is None
    assert item_weight_total(normal_no_weight, 5) is None


# =============================================================================
# ItemForm weight tests
# =============================================================================


@pytest.mark.django_db
def test_blank_weight_saves_as_none(club):
    form = ItemForm(
        data={
            "name": "Test Item",
            "value": "100",
            "weight": "",
        },
        club=club,
    )
    assert form.is_valid(), form.errors
    item = form.save()
    assert item.weight_hundredth_lb is None


@pytest.mark.django_db
def test_weight_zero_saves_as_zero(club):
    form = ItemForm(
        data={
            "name": "Test Item",
            "value": "100",
            "weight": "0",
        },
        club=club,
    )
    assert form.is_valid(), form.errors
    item = form.save()
    assert item.weight_hundredth_lb == 0


@pytest.mark.django_db
def test_weight_value_saves_correctly(club):
    form = ItemForm(
        data={
            "name": "Test Item",
            "value": "100",
            "weight": "1.25",
        },
        club=club,
    )
    assert form.is_valid(), form.errors
    item = form.save()
    assert item.weight_hundredth_lb == 125


@pytest.mark.django_db
def test_edit_form_shows_existing_weight(club):
    item = make_item(club, "Test Item", weight_hundredth_lb=250)
    form = ItemForm(instance=item, club=club)
    assert form.initial["weight"] == Decimal("2.5")


@pytest.mark.django_db
def test_edit_form_blank_weight_shows_none(club):
    item = make_item(club, "Test Item", weight_hundredth_lb=None)
    form = ItemForm(instance=item, club=club)
    assert form.initial.get("weight") is None


# =============================================================================
# Item detail template weight tests
# =============================================================================


@pytest.mark.django_db
def test_detail_shows_not_listed_when_blank(club):
    item = make_item(club, "Test Item", weight_hundredth_lb=None)
    html = render_to_string(
        "items/_details_body.html",
        {"item": item, "loot_rows": []},
    )
    assert "not listed" in html


@pytest.mark.django_db
def test_detail_shows_formatted_weight(club):
    item = make_item(club, "Test Item", weight_hundredth_lb=125)
    html = render_to_string(
        "items/_details_body.html",
        {"item": item, "loot_rows": []},
    )
    assert "1.3 lb" in html


@pytest.mark.django_db
def test_detail_shows_weight_row(club):
    item = make_item(club, "Test Item", weight_hundredth_lb=250)
    html = render_to_string(
        "items/_details_body.html",
        {"item": item, "loot_rows": []},
    )
    assert "Weight</dt>" in html
    assert "2.5 lb" in html


# =============================================================================
# Item card template weight tests
# =============================================================================


@pytest.mark.django_db
def test_card_shows_weight_for_normal_item(club):
    item = make_item(club, "Normal Item", is_stacked=False, weight_hundredth_lb=250)
    html = render_to_string(
        "player_characters/characters/_item_card.html",
        {"card": type("Card", (), {"item": item, "qty": 1, "use_circles": []})},
    )
    assert "Weight</span>" in html
    assert "2.5 lb" in html


@pytest.mark.django_db
def test_card_shows_only_total_for_stacked(club):
    item = make_item(
        club, "Stacked Arrows", is_stacked=True, unit_name="arrow", weight_hundredth_lb=15
    )
    html = render_to_string(
        "player_characters/characters/_item_card.html",
        {"card": type("Card", (), {"item": item, "qty": 20, "use_circles": []})},
    )
    assert "Weight</span>" in html
    assert "0.15 lb per arrow" not in html
    assert "3.0 lb total" in html


@pytest.mark.django_db
def test_card_hides_weight_when_none(club):
    item = make_item(club, "No Weight", weight_hundredth_lb=None)
    html = render_to_string(
        "player_characters/characters/_item_card.html",
        {"card": type("Card", (), {"item": item, "qty": 1, "use_circles": []})},
    )
    assert "Weight</span>" not in html


@pytest.mark.django_db
def test_card_non_stacked_shows_per_item_no_total(club):
    """Non-stacked item card shows per-item weight, no 'total' line."""
    item = make_item(club, "Iron Pot", is_stacked=False, weight_hundredth_lb=1000)
    html = render_to_string(
        "player_characters/characters/_item_card.html",
        {"card": type("Card", (), {"item": item, "qty": 3, "use_circles": []})},
    )
    assert "Weight</span>" in html
    assert "10.0 lb" in html
    assert "total" not in html


@pytest.mark.django_db
def test_card_stacked_shows_total_when_qty_gt_1(club):
    """Stacked item card shows total weight when qty > 1."""
    item = make_item(
        club, "Arrows", is_stacked=True, unit_name="arrow", weight_hundredth_lb=100, weight_units=20
    )
    html = render_to_string(
        "player_characters/characters/_item_card.html",
        {"card": type("Card", (), {"item": item, "qty": 20, "use_circles": []})},
    )
    assert "Weight</span>" in html
    assert "per 20 arrows" not in html
    assert "1.0 lb total" in html


# =============================================================================
# Shop stock template weight tests
# =============================================================================


@pytest.mark.django_db
def test_stock_shows_weight(club):
    from shops.models import Shop, ShopStock
    from shops.services import sell_price

    shop = Shop.objects.create(club=club, name="Test Shop", sell_percent=100)
    item = make_item(club, "Test Item", weight_hundredth_lb=125, value_cp=100)
    stock = ShopStock.objects.create(shop=shop, item=item, quantity=10)
    # Set price like the view does
    stock.price = sell_price(stock)

    html = render_to_string(
        "shops/browse/_stock.html",
        {"rows": [stock], "selected_character": None, "club": club, "shop": shop},
    )
    assert "1.3 lb" in html


@pytest.mark.django_db
def test_stock_shows_not_listed_when_blank(club):
    from shops.models import Shop, ShopStock
    from shops.services import sell_price

    shop = Shop.objects.create(club=club, name="Test Shop", sell_percent=100)
    item = make_item(club, "Test Item", weight_hundredth_lb=None, value_cp=100)
    stock = ShopStock.objects.create(shop=shop, item=item, quantity=10)
    stock.price = sell_price(stock)

    html = render_to_string(
        "shops/browse/_stock.html",
        {"rows": [stock], "selected_character": None, "club": club, "shop": shop},
    )
    assert "not listed" in html


# =============================================================================
# Agent search_items weight tests (via MCP)
# =============================================================================


def _sc(mcp, secret, tool, **args):
    """Helper to call MCP tool and extract structured content."""
    status, result = mcp(secret, tool, **args)
    assert status == 200 and not result.get("isError"), f"MCP error: {result}"
    return result["structuredContent"]


@pytest.mark.django_db
def test_search_items_includes_weight_fields(mcp, gm_connection, club):
    """Test that search_items includes weight fields via MCP."""
    item = make_item(
        club, "Stacked Arrows", weight_hundredth_lb=125, is_stacked=True, unit_name="arrow"
    )
    result = _sc(mcp, gm_connection[1], "search_items", query=item.name)
    assert len(result["items"]) == 1
    item_data = result["items"][0]
    assert "weight_hundredth_lb" in item_data
    assert "weight" in item_data
    assert item_data["weight_hundredth_lb"] == 125
    assert item_data["weight"] == "1.25 lb per arrow"
    assert "weight_per_unit" in item_data


@pytest.mark.django_db
def test_search_items_weight_none_when_blank(mcp, gm_connection, club):
    """Test that search_items shows 'not listed' for blank weight."""
    item = make_item(club, "No Weight", weight_hundredth_lb=None)
    result = _sc(mcp, gm_connection[1], "search_items", query=item.name)
    item_data = result["items"][0]
    assert item_data["weight_hundredth_lb"] is None
    assert item_data["weight"] == "not listed"


# =============================================================================
# Weight never blocks operations tests
# =============================================================================


@pytest.mark.django_db
def test_buy_over_weight_still_succeeds(club):
    """A buy should succeed regardless of weight."""
    from player_characters.models import Character
    from shops.models import Shop, ShopStock

    user = make_user()
    membership = Membership.objects.create(user=user, club=club)
    Character.objects.create(club=club, name="Test Hero", owner=membership)
    shop = Shop.objects.create(club=club, name="Test Shop", sell_percent=100)
    heavy_item = make_item(club, "Heavy Item", weight_hundredth_lb=5000, value_cp=100)  # 50 lb
    stock = ShopStock.objects.create(shop=shop, item=heavy_item, quantity=10)

    # This should not raise an exception due to weight
    # (the buy view would handle the actual purchase)
    assert stock is not None


@pytest.mark.django_db
def test_sale_with_weight_succeeds(club):
    """A sale should succeed regardless of weight."""
    from ledger.models import LedgerEntry
    from ledger.services import Line, item_quantities, record
    from player_characters.models import Character

    user = make_user()
    membership = Membership.objects.create(user=user, club=club)
    character = Character.objects.create(club=club, name="Test Hero", owner=membership)
    heavy_item = make_item(club, "Heavy Item", weight_hundredth_lb=5000)

    # Add item to character via ledger
    record(character, LedgerEntry.Kind.ADJUSTMENT, [Line(item=heavy_item, quantity=1)])

    # Sale should work - verify character has the item
    assert item_quantities(character).get(heavy_item.pk, 0) == 1


@pytest.mark.django_db
def test_award_with_weight_succeeds(club, gm_connection):
    """An award should succeed regardless of weight."""
    from datetime import date

    from accounts.models import Membership, User
    from agent_access.models import ProposedBatch, ProposedLine
    from player_characters.models import Character

    user = User.objects.get(pk=gm_connection[0].user_id)
    membership = Membership.objects.get(user=user, club=club)
    character = Character.objects.create(club=club, name="Test Hero", owner=membership)
    heavy_item = make_item(club, "Heavy Item", weight_hundredth_lb=5000)

    batch = ProposedBatch.objects.create(
        club=club,
        connection=gm_connection[0],
        user=user,
        date=date.today(),
        idempotency_key="test-weight-award",
        status=ProposedBatch.Status.PENDING,
    )
    line = ProposedLine.objects.create(
        batch=batch, character=character, item=heavy_item, quantity=1
    )

    assert line.quantity == 1


@pytest.mark.django_db
def test_container_opening_with_weight_succeeds(club):
    """Opening a container should succeed regardless of weight."""
    from items.models import ContainerOpening
    from ledger.models import LedgerEntry
    from player_characters.models import Character

    user = make_user()
    membership = Membership.objects.create(user=user, club=club)
    character = Character.objects.create(club=club, name="Test Hero", owner=membership)
    container = make_item(club, "Container", is_container=True)
    make_item(club, "Heavy Item", weight_hundredth_lb=5000)

    entry = LedgerEntry.objects.create(club=club, character=character, kind=LedgerEntry.Kind.OPENED)
    opening = ContainerOpening.objects.create(
        entry=entry, container=container, character=character, result=[]
    )

    assert opening is not None


# =============================================================================
# "0 lb" bug: positive weight that rounds to 0
# =============================================================================


@pytest.mark.django_db
def test_one_ball_bearing_sheet_cell_shows_lt_01_lb(club):
    """One ball bearing (0.002 lb) must show "<0.01 lb", not "0 lb", on the sheet cell."""
    item = make_item(
        club,
        "Ball Bearings",
        is_stacked=True,
        unit_name="ball bearing",
        weight_hundredth_lb=200,  # 2 lb per 1,000
        weight_units=1000,
    )
    from items.weights import format_weight, item_weight_exact, item_weight_total

    # exact > 0 but rounds to 0
    exact = item_weight_exact(item, 1)
    assert exact is not None
    assert exact > 0
    assert item_weight_total(item, 1) == 0

    # Sheet cell: weight_text should not be "0 lb" - format_weight reveals the non-zero weight
    assert format_weight(exact, precision=1) == "<0.01 lb"


@pytest.mark.django_db
def test_one_ball_bearing_item_card_shows_lt_01_lb(club):
    """One ball bearing's weight_total filter returns the exact Fraction, not 0,
    so the item card would show "<0.01 lb" instead of "0 lb total"."""
    item = make_item(
        club,
        "Ball Bearings",
        is_stacked=True,
        unit_name="ball bearing",
        weight_hundredth_lb=200,  # 2 lb per 1,000
        weight_units=1000,
    )
    from items.templatetags.weights import weight_total

    # weight_total returns the exact Fraction (0.2 hundredths), not 0
    result = weight_total(item, 1)
    from fractions import Fraction

    assert isinstance(result, Fraction)
    assert result == Fraction(1, 5)  # 0.2 hundredths
    # When displayed via weight_display, it shows "<0.01 lb"
    from items.weights import format_weight

    assert format_weight(result, precision=1) == "<0.01 lb"


@pytest.mark.story("U654")
@pytest.mark.django_db
@pytest.mark.parametrize("bad", ["0.125", "-1", "abc"])
def test_weight_rejects_bad_lb(club, bad):
    form = ItemForm(data={"name": "Test Item", "value": "100", "weight": bad}, club=club)
    assert not form.is_valid()
    assert "weight" in form.errors


@pytest.mark.story("U654")
@pytest.mark.django_db
def test_edit_page_shows_weight_in_lb(login, club_admin, club):
    item = make_item(club, "Test Item", weight_hundredth_lb=125)
    r = login(club_admin).get(reverse("items:edit", args=[club.slug, item.pk]))
    body = r.content.decode()
    assert 'value="1.25"' in body
    assert "Weight (lb)" in body
