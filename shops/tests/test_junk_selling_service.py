"""Unit tests for the shared junk selling service (shops.services.junk_selling)."""

from unittest.mock import patch

import pytest
from django.http import QueryDict

from items.models import Item
from ledger.services import Line, record
from player_characters.junk import set_junk
from quests.models import Quest, QuestRequirement
from shops.selling import SellLineError
from shops.services import ShopError
from shops.services.junk_selling import (
    build_junk_rows,
    execute_sell_junk,
    parse_sell_form,
    rows_total,
    sell_junk_post,
)


@pytest.mark.django_db
class TestBuildJunkRows:
    """Tests for build_junk_rows function."""

    def test_empty_junk_returns_empty_list(self, character, shop, always_open):
        """When character has no junked items, returns empty list."""
        rows = build_junk_rows(character, shop)
        assert rows == []

    def test_returns_rows_with_correct_structure(self, character, shop, item, player, always_open):
        """Returns rows with item, junk, line_total, pays_zero, quests, ticked, quantity."""
        record(character, "award", [Line(item=item, quantity=3)])
        set_junk(character, item, 3, player)

        rows = build_junk_rows(character, shop)
        assert len(rows) == 1
        row = rows[0]
        assert row["item"] == item
        assert row["junk"] == 3
        assert row["quantity"] == 3
        # line_total uses shop's buy_percent (50% by default)
        expected_total = item.value_cp * 3 * shop.buy_percent // 100
        assert row["line_total"] == expected_total
        assert row["pays_zero"] is False
        assert row["quests"] == []
        assert row["ticked"] is True  # No quests -> pre-ticked by default

    def test_quest_blocked_item_not_ticked_has_warning(
        self, character, shop, item, player, always_open
    ):
        """Quest-blocked items have quest warning and are not pre-ticked."""
        record(character, "award", [Line(item=item, quantity=3)])
        set_junk(character, item, 3, player)

        quest = Quest.objects.create(club=shop.club, name="Need Ropes")
        QuestRequirement.objects.create(quest=quest, item=item, quantity=2)

        rows = build_junk_rows(character, shop)
        assert len(rows) == 1
        row = rows[0]
        assert row["quests"] == [quest]  # Returns Quest objects
        assert row["ticked"] is False  # Not pre-ticked when quest-blocked

    def test_zero_price_stacked_item_pays_zero_flag(self, character, shop, player, always_open):
        """Stacked items with zero price get pays_zero=True."""
        # Create a stacked item with zero value
        stacked_item = Item.objects.create(
            club=shop.club,
            name="Worthless Dust",
            value_cp=0,
            is_stacked=True,
            unit_name="pinch",
        )
        record(character, "award", [Line(item=stacked_item, quantity=10)])
        set_junk(character, stacked_item, 10, player)

        rows = build_junk_rows(character, shop)
        assert len(rows) == 1
        row = rows[0]
        assert row["pays_zero"] is True
        assert row["line_total"] == 0

    def test_posted_quantities_override_junk_quantities(
        self, character, shop, item, player, always_open
    ):
        """Posted quantities from form override stored junk quantities."""
        record(character, "award", [Line(item=item, quantity=5)])
        set_junk(character, item, 5, player)

        # Form posted with quantity 2
        posted = {"quantities": {item.pk: 2}, "ticked": set()}
        rows = build_junk_rows(character, shop, posted=posted)
        assert len(rows) == 1
        assert rows[0]["quantity"] == 2

    def test_multiple_items_sorted_by_name(self, character, shop, item, torch, player, always_open):
        """Multiple junked items are sorted by item name."""
        record(character, "award", [Line(item=item, quantity=2), Line(item=torch, quantity=3)])
        set_junk(character, item, 2, player)
        set_junk(character, torch, 3, player)

        rows = build_junk_rows(character, shop)
        assert len(rows) == 2
        # Should be sorted by name (Rope < Torch alphabetically)
        assert rows[0]["item"].name == item.name  # Rope
        assert rows[1]["item"].name == "Torch"


@pytest.mark.django_db
class TestParseSellForm:
    """Tests for parse_sell_form function."""

    def test_empty_form_returns_error(self, character, shop, always_open):
        """Empty form returns error about no items ticked."""
        form_data = QueryDict("", mutable=True)
        lines, error, posted = parse_sell_form(form_data, character, shop)
        assert lines == []
        assert error == "Tick at least one item."
        assert posted == {"ticked": set(), "quantities": {}}

    def test_valid_form_returns_lines_and_posted(self, character, shop, item, player, always_open):
        """Valid form with ticked item and quantity returns lines and posted data."""
        record(character, "award", [Line(item=item, quantity=3)])
        set_junk(character, item, 3, player)

        form_data = QueryDict("", mutable=True)
        form_data.appendlist("item", str(item.pk))
        form_data[f"qty_{item.pk}"] = "2"
        lines, error, posted = parse_sell_form(form_data, character, shop)

        assert error is None
        assert len(lines) == 1
        assert lines[0] == (item, 2)
        assert posted["quantities"].get(item.pk) == 2
        assert str(item.pk) in posted["ticked"]

    def test_quantity_exceeds_available_returns_error(
        self, character, shop, item, player, always_open
    ):
        """Quantity exceeding available junk returns validation error."""
        record(character, "award", [Line(item=item, quantity=3)])
        set_junk(character, item, 3, player)

        form_data = QueryDict("", mutable=True)
        form_data.appendlist("item", str(item.pk))
        form_data[f"qty_{item.pk}"] = "5"
        lines, error, posted = parse_sell_form(form_data, character, shop)

        assert error is not None
        assert "choose a quantity from 1 to 3" in error
        assert lines == []

    def test_zero_quantity_returns_error(self, character, shop, item, player, always_open):
        """Zero quantity returns validation error."""
        record(character, "award", [Line(item=item, quantity=3)])
        set_junk(character, item, 3, player)

        form_data = QueryDict("", mutable=True)
        form_data.appendlist("item", str(item.pk))
        form_data[f"qty_{item.pk}"] = "0"
        lines, error, posted = parse_sell_form(form_data, character, shop)

        assert error is not None
        assert "choose a quantity from 1 to 3" in error

    def test_negative_quantity_returns_error(self, character, shop, item, player, always_open):
        """Negative quantity returns validation error (parsed as negative, fails range check)."""
        record(character, "award", [Line(item=item, quantity=3)])
        set_junk(character, item, 3, player)

        form_data = QueryDict("", mutable=True)
        form_data.appendlist("item", str(item.pk))
        form_data[f"qty_{item.pk}"] = "-1"
        lines, error, posted = parse_sell_form(form_data, character, shop)

        assert error is not None
        assert "choose a quantity from 1 to 3" in error

    def test_non_digit_quantity_returns_error(self, character, shop, item, player, always_open):
        """Non-digit quantity returns validation error (treated as missing, fails range check)."""
        record(character, "award", [Line(item=item, quantity=3)])
        set_junk(character, item, 3, player)

        form_data = QueryDict("", mutable=True)
        form_data.appendlist("item", str(item.pk))
        form_data[f"qty_{item.pk}"] = "abc"
        lines, error, posted = parse_sell_form(form_data, character, shop)

        assert error is not None
        assert "choose a quantity from 1 to 3" in error

    def test_missing_quantity_for_ticked_item_returns_error(
        self, character, shop, item, player, always_open
    ):
        """Ticked item without quantity returns validation error."""
        record(character, "award", [Line(item=item, quantity=3)])
        set_junk(character, item, 3, player)

        form_data = QueryDict("", mutable=True)
        form_data.appendlist("item", str(item.pk))
        # No qty_ field
        lines, error, posted = parse_sell_form(form_data, character, shop)

        assert error is not None
        assert "choose a quantity from 1 to 3" in error

    def test_multiple_items_all_valid(self, character, shop, item, torch, player, always_open):
        """Multiple ticked items with valid quantities all returned."""
        record(character, "award", [Line(item=item, quantity=3), Line(item=torch, quantity=4)])
        set_junk(character, item, 3, player)
        set_junk(character, torch, 4, player)

        form_data = QueryDict("", mutable=True)
        form_data.appendlist("item", str(item.pk))
        form_data.appendlist("item", str(torch.pk))
        form_data[f"qty_{item.pk}"] = "2"
        form_data[f"qty_{torch.pk}"] = "3"
        lines, error, posted = parse_sell_form(form_data, character, shop)

        assert error is None
        assert len(lines) == 2
        assert (item, 2) in lines
        assert (torch, 3) in lines
        assert posted["quantities"].get(item.pk) == 2
        assert posted["quantities"].get(torch.pk) == 3
        assert str(item.pk) in posted["ticked"]
        assert str(torch.pk) in posted["ticked"]

    def test_one_invalid_line_fails_entire_form(
        self, character, shop, item, torch, player, always_open
    ):
        """One invalid line (e.g., quantity too high) fails the entire form."""
        record(character, "award", [Line(item=item, quantity=3), Line(item=torch, quantity=4)])
        set_junk(character, item, 3, player)
        set_junk(character, torch, 4, player)

        # torch quantity exceeds available
        form_data = QueryDict("", mutable=True)
        form_data.appendlist("item", str(item.pk))
        form_data.appendlist("item", str(torch.pk))
        form_data[f"qty_{item.pk}"] = "2"
        form_data[f"qty_{torch.pk}"] = "5"  # Only 4 available
        lines, error, posted = parse_sell_form(form_data, character, shop)

        assert error is not None
        assert lines == []


@pytest.mark.django_db
class TestExecuteSellJunk:
    """Tests for execute_sell_junk function."""

    def test_sells_items_and_clears_junk(self, character, shop, item, torch, player, always_open):
        """Sells items, reduces inventory, clears junk status for sold-out items."""
        record(character, "award", [Line(item=item, quantity=3), Line(item=torch, quantity=4)])
        set_junk(character, item, 3, player)
        set_junk(character, torch, 4, player)

        lines = [(item, 2), (torch, 4)]
        entries = execute_sell_junk(character, shop, lines, actor=player)

        # Check ledger entries created
        assert len(entries) == 2
        # Check inventory reduced
        from ledger.services import item_quantities

        assert item_quantities(character)[item.pk] == 1
        assert item_quantities(character).get(torch.pk, 0) == 0
        # Check junk rows updated
        from player_characters.junk import junk_rows

        assert [(r.item, r.quantity) for r in junk_rows(character)] == [(item, 1)]

    def test_sell_many_raises_on_error(self, character, shop, item, torch, player, always_open):
        """If sell_many raises SellLineError, it propagates."""
        record(character, "award", [Line(item=item, quantity=3)])
        set_junk(character, item, 3, player)

        # Try to sell more than available
        lines = [(item, 5)]
        with pytest.raises(SellLineError):
            execute_sell_junk(character, shop, lines, actor=player)

    def test_returns_ledger_entries(self, character, shop, item, player, always_open):
        """Returns the ledger entries created by sell_many."""
        record(character, "award", [Line(item=item, quantity=3)])
        set_junk(character, item, 3, player)

        lines = [(item, 2)]
        entries = execute_sell_junk(character, shop, lines, actor=player)

        assert len(entries) == 1
        assert entries[0].kind == "sale"
        assert entries[0].character == character
        assert entries[0].shop == shop


@pytest.mark.django_db
class TestBuildJunkRowsEdgeCases:
    """Edge case tests for build_junk_rows."""

    def test_quest_blocked_with_multiple_quests(self, character, shop, item, player, always_open):
        """Item needed by multiple quests lists all quest names."""
        record(character, "award", [Line(item=item, quantity=5)])
        set_junk(character, item, 5, player)

        quest1 = Quest.objects.create(club=shop.club, name="Quest One")
        quest2 = Quest.objects.create(club=shop.club, name="Quest Two")
        QuestRequirement.objects.create(quest=quest1, item=item, quantity=2)
        QuestRequirement.objects.create(quest=quest2, item=item, quantity=3)

        rows = build_junk_rows(character, shop)
        assert len(rows) == 1
        assert {q.name for q in rows[0]["quests"]} == {"Quest One", "Quest Two"}
        assert rows[0]["ticked"] is False

    def test_posted_quantity_zero_still_in_posted(self, character, shop, item, player, always_open):
        """Posted quantity of 0 is preserved in posted dict for form re-render."""
        record(character, "award", [Line(item=item, quantity=3)])
        set_junk(character, item, 3, player)

        posted = {"quantities": {item.pk: 0}, "ticked": set()}
        rows = build_junk_rows(character, shop, posted=posted)
        assert rows[0]["quantity"] == 0

    def test_non_junked_items_not_in_rows(self, character, shop, item, player, always_open):
        """Items in inventory but not marked as junk don't appear in rows."""
        record(character, "award", [Line(item=item, quantity=3)])
        # NOT calling set_junk

        rows = build_junk_rows(character, shop)
        assert rows == []

    # test_junk_quantity_greater_than_inventory removed: set_junk prevents junk > owned


@pytest.mark.django_db
class TestRowsTotal:
    """Tests for rows_total function."""

    def test_empty_rows_returns_zero(self):
        """Empty rows list returns zero."""
        assert rows_total([]) == 0

    def test_sums_only_ticked_with_valid_quantity(
        self, character, shop, item, torch, player, always_open
    ):
        """Sums line_total only for ticked rows with 1 <= quantity <= junk."""
        record(character, "award", [Line(item=item, quantity=3), Line(item=torch, quantity=4)])
        set_junk(character, item, 3, player)
        set_junk(character, torch, 4, player)

        # Both ticked with valid quantities
        rows = build_junk_rows(
            character,
            shop,
            posted={
                "ticked": {str(item.pk), str(torch.pk)},
                "quantities": {item.pk: 2, torch.pk: 3},
            },
        )
        # line_total = value * quantity * buy_percent / 100
        expected = rows[0]["line_total"] + rows[1]["line_total"]
        assert rows_total(rows) == expected

    def test_excludes_unticked_rows(self, character, shop, item, torch, player, always_open):
        """Unticked rows are not included in total."""
        record(character, "award", [Line(item=item, quantity=3), Line(item=torch, quantity=4)])
        set_junk(character, item, 3, player)
        set_junk(character, torch, 4, player)

        # Only item ticked
        rows = build_junk_rows(
            character,
            shop,
            posted={
                "ticked": {str(item.pk)},
                "quantities": {item.pk: 2, torch.pk: 3},
            },
        )
        assert rows_total(rows) == rows[0]["line_total"]

    def test_excludes_quantity_zero(self, character, shop, item, player, always_open):
        """Rows with quantity 0 are not included."""
        record(character, "award", [Line(item=item, quantity=3)])
        set_junk(character, item, 3, player)

        rows = build_junk_rows(
            character,
            shop,
            posted={
                "ticked": {str(item.pk)},
                "quantities": {item.pk: 0},
            },
        )
        assert rows_total(rows) == 0

    def test_excludes_quantity_exceeds_junk(self, character, shop, item, player, always_open):
        """Rows with quantity > junk are not included."""
        record(character, "award", [Line(item=item, quantity=3)])
        set_junk(character, item, 3, player)

        rows = build_junk_rows(
            character,
            shop,
            posted={
                "ticked": {str(item.pk)},
                "quantities": {item.pk: 5},
            },
        )
        assert rows_total(rows) == 0

    def test_includes_quantity_equal_to_junk(self, character, shop, item, player, always_open):
        """Rows with quantity == junk are included."""
        record(character, "award", [Line(item=item, quantity=3)])
        set_junk(character, item, 3, player)

        rows = build_junk_rows(
            character,
            shop,
            posted={
                "ticked": {str(item.pk)},
                "quantities": {item.pk: 3},
            },
        )
        assert rows_total(rows) == rows[0]["line_total"]


@pytest.mark.django_db
class TestSellJunkPost:
    """Tests for sell_junk_post function."""

    def test_success_sells_and_returns_entries(
        self, character, shop, item, player, always_open, client
    ):
        """Valid POST sells items and returns ledger entries."""
        record(character, "award", [Line(item=item, quantity=3)])
        set_junk(character, item, 3, player)

        from django.test import Client

        c = Client()
        c.force_login(player)
        response = c.post("/", {"item": [str(item.pk)], f"qty_{item.pk}": "2"})
        # Use the request from the response
        request = response.wsgi_request

        error, posted, entries = sell_junk_post(request, character, shop, request.POST)

        assert error is None
        assert posted is None
        assert len(entries) == 1
        assert entries[0].kind == "sale"

    def test_returns_error_when_nothing_ticked(
        self, character, shop, item, player, always_open, client
    ):
        """Returns error when no items ticked."""
        record(character, "award", [Line(item=item, quantity=3)])
        set_junk(character, item, 3, player)

        from django.test import Client

        c = Client()
        c.force_login(player)
        response = c.post("/", {})
        request = response.wsgi_request

        error, posted, entries = sell_junk_post(request, character, shop, request.POST)

        assert error == "Tick at least one item."
        assert posted is not None
        assert entries is None

    def test_returns_posted_on_validation_error(
        self, character, shop, item, player, always_open, client
    ):
        """Returns posted data for re-render on validation error."""
        record(character, "award", [Line(item=item, quantity=3)])
        set_junk(character, item, 3, player)

        # Quantity too high
        from django.test import Client

        c = Client()
        c.force_login(player)
        response = c.post("/", {"item": [str(item.pk)], f"qty_{item.pk}": "5"})
        request = response.wsgi_request

        error, posted, entries = sell_junk_post(request, character, shop, request.POST)

        assert error is not None
        assert "choose a quantity from 1 to 3" in error
        assert posted is not None
        assert posted["quantities"].get(item.pk) == 5
        assert entries is None

    def test_catches_shop_error(self, character, shop, item, player, always_open, client):
        """ShopError is caught and returned as error message."""
        record(character, "award", [Line(item=item, quantity=3)])
        set_junk(character, item, 3, player)

        from django.test import Client

        c = Client()
        c.force_login(player)

        with patch(
            "shops.services.junk_selling.execute_sell_junk", side_effect=ShopError("Shop is closed")
        ):
            response = c.post("/", {"item": [str(item.pk)], f"qty_{item.pk}": "2"})
            request = response.wsgi_request

            error, posted, entries = sell_junk_post(request, character, shop, request.POST)

            assert error == "Shop is closed"
            assert posted is not None
            assert entries is None

    def test_catches_life_error(self, character, shop, item, player, always_open, client):
        """LifeError is caught and returned as error message."""
        record(character, "award", [Line(item=item, quantity=3)])
        set_junk(character, item, 3, player)

        from django.test import Client

        from player_characters.life import LifeError

        c = Client()
        c.force_login(player)

        with patch(
            "shops.services.junk_selling.execute_sell_junk",
            side_effect=LifeError("Character is dead"),
        ):
            response = c.post("/", {"item": [str(item.pk)], f"qty_{item.pk}": "2"})
            request = response.wsgi_request

            error, posted, entries = sell_junk_post(request, character, shop, request.POST)

            assert error == "Character is dead"
            assert posted is not None
            assert entries is None

    def test_other_exceptions_propagate(self, character, shop, item, player, always_open, client):
        """Other exceptions (not ShopError or LifeError) propagate."""
        record(character, "award", [Line(item=item, quantity=3)])
        set_junk(character, item, 3, player)

        from django.test import Client

        c = Client()
        c.force_login(player)

        with patch(
            "shops.services.junk_selling.execute_sell_junk", side_effect=ValueError("Unexpected")
        ):
            response = c.post("/", {"item": [str(item.pk)], f"qty_{item.pk}": "2"})
            request = response.wsgi_request

            with pytest.raises(ValueError, match="Unexpected"):
                sell_junk_post(request, character, shop, request.POST)
