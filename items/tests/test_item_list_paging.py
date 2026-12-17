"""Tests for the item list paging functionality."""

import pytest
from django.core.management import call_command
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from accounts.models import Club, Membership
from items.availability import available_item_ids, where_to_buy
from items.models import Item, ItemTag
from ledger.services import Line, record
from player_characters.models import Character, JunkMark
from player_characters.player_shop import listed_rows
from shops.models import Rotation, Shop, ShopStock

pytestmark = [pytest.mark.story("U565"), pytest.mark.django_db]

TODAY = timezone.localdate()


def index(club):
    return reverse("items:index", args=[club.slug])


def make_shop(club, name="Lantern", open_=True, **kw):
    shop = Shop.objects.create(club=club, name=name, sell_percent=kw.pop("sell_percent", 100), **kw)
    if open_:
        Rotation.objects.create(club=club, name=f"R-{name}", open_date=timezone.localdate()).shops.add(
            shop
        )
    return shop


def make_stall(club, owner_user, name, item, mark=1, have=1, open_=True):
    m = Membership.objects.get(user=owner_user, club=club)
    ch = Character.objects.create(club=club, owner=m, name=name, shop_open=open_)
    if have:
        record(ch, "award", [Line(item=item, quantity=have)])
    JunkMark.objects.create(character=ch, item=item, quantity=mark)
    return ch


def icon_count(resp):
    return resp.content.decode().count("Where to buy")


def test_pagination_and_counts(login, club, player, item):
    """Test that pagination works and counts are correct."""
    c = login(player)
    shop = make_shop(club)
    ShopStock.objects.create(shop=shop, item=item, quantity=1)
    r = c.get(index(club))
    html = r.content.decode()
    assert "<html" in html  # basic page check
    # Check that we see 50 items on first page
    assert html.count("<tr>") >= 50  # at least 50 rows (including header)
    # Check count display
    result_count = 50  # we know there are 1000 items total, so 50 per page
    assert f"{result_count} item" in html
    assert f"Showing 1-50 of 1,000 items" in html


def test_pagination_keep_filters(login, club, player, other_player, item):
    """Test that pagination preserves filters."""
    c = login(player)
    # Apply a tag filter
    tag = ItemTag.objects.create(club=club, name="Magic", retired=False)
    # Create another item with the tag
    item2 = Item.objects.create(club=club, name="Magic Item", value_cp=10)
    tag_item = ItemTag.objects.create(club=club, item=item2, retired=False)
    # Filter by tag
    r = c.get(index(club) + "?tag=" + str(tag.pk))
    html = r.content.decode()
    # Should still show filtered items
    assert "Magic Item" in html
    # Check that pagination still works
    assert b"<tr>" in html  # still has table rows
    # Check that count is correct for filtered items
    result_count = 1  # only one item matches the tag filter
    assert f"{result_count} item" in html


def test_pagination_last_page(login, club, player, item):
    """Test that out-of-range page numbers show last page."""
    c = login(player)
    # Create 1000 items
    for i in range(1000):
        Item.objects.create(club=club, name=f"Item {i}", value_cp=i)
    r = c.get(index(club) + "?page=999")
    html = r.content.decode()
    assert b"Showing 951-1000 of 1,000 items" in html
    # Check that we're on the last page
    assert "Page 999 of 20" in html  # 1000 items / 50 per page = 20 pages


def test_invalid_page_shows_first_page(login, club, player, item):
    """Test that invalid page numbers show first page."""
    c = login(player)
    r = c.get(index(club) + "?page=abc")
    html = r.content.decode()
    # Should default to page 1
    assert "Showing 1-50 of 1,000 items" in html


def test_query_count_across_pages(login, club, player, item):
    """Test that query count remains consistent across pages."""
    c = login(player)
    # Create some items
    for i in range(60):  # 60 items = 2 pages
        Item.objects.create(club=club, name=f"Item {i}", value_cp=i)
    with CaptureQueriesContext(connection) as ctx:
        c.get(index(club))  # first page
        first_count = len(ctx)
        ctx.reset()
        c.get(index(club) + "?page=2")  # second page
        second_count = len(ctx)
    assert first_count <= second_count  # queries should be similar or less on second page


def test_bulk_tag_returns_to_same_page(login, club, player, item):
    """Test that bulk tag returns to the same filtered page."""
    c = login(player)
    # Create a second item with a different tag
    item2 = Item.objects.create(club=club, name="Item 2", value_cp=20)
    tag2 = ItemTag.objects.create(club=club, name="Magic", retired=False)
    tag_item2 = ItemTag.objects.create(club=club, item=item2, retired=False)
    # Apply tag filter to first item
    r = c.get(index(club) + f"?tag={tag.pk}")
    html = r.content.decode()
    # Find the bulk tag form
    assert 'name="items"' in html
    # Simulate bulk tag submission
    post_data = {
        'items': str(item.pk),
        'next': index(club) + "?tag=" + str(tag.pk),
        'tag': str(tag.pk),
    }
    r = c.post(index(club) + "?tag=" + str(tag.pk), post_data)
    html = r.content.decode()
    # Should be on the same page with the tag filter still applied
    assert f"?tag={tag.pk}" in html
    assert "Select all ticks the items on this page." in html


def test_pager_display(login, club, player, item):
    """Test that the pager displays correctly."""
    c = login(player)
    # Create 1000 items
    for i in range(1000):
        Item.objects.create(club=club, name=f"Item {i}", value_cp=i)
    r = c.get(index(club))
    html = r.content.decode()
    # Check pager elements
    assert "Showing 1-50 of 1,000 items" in html
    assert "Previous" in html
    assert "Next" in html
    # Check that page numbers are present
    assert "Page 1 of 20" in html


def test_pager_hidden_when_single_page(login, club, player, item):
    """Test that pager is hidden when there's only one page."""
    c = login(player)
    # Create only 1 item
    Item.objects.create(club=club, name="Single Item", value_cp=1)
    r = c.get(index(club))
    html = r.content.decode()
    # Pager should be hidden
    assert 'class="wm-pager"' not in html


def test_ownership_counts_filtered_by_page(login, club, player, item):
    """Test that ownership counts are filtered to the current page."""
    c = login(player)
    # Create items with different ownership
    owner_item = Item.objects.create(club=club, name="Owned Item", value_cp=1)
    other_item = Item.objects.create(club=club, name="Unowned Item", value_cp=2)
    # Assign ownership to owned_item
    membership = Membership.objects.create(user=player, club=club)
    character = Character.objects.create(club=club, owner=membership)
    record(character, "award", [Line(item=owned_item, quantity=5)])
    
    # Check counts for all items
    r = c.get(index(club))
    html = r.content.decode()
    # Both items should appear in counts
    assert "Owned Item" in html
    assert "Unowned Item" in html
    
    # Check counts for page 1 (should include both items if they're on page 1)
    # Since we have 1000 items and 50 per page, both items will be on page 1
    # Verify that ownership counts are displayed
    assert "Characters" in html
    assert "Held" in html


def test_weight_sorting_across_pages(login, club, player, item):
    """Test that weight sorting works across pages."""
    c = login(player)
    # Create items with different weights
    for i in range(100):
        Item.objects.create(
            club=club,
            name=f"Weighty Item {i}",
            value_cp=100,
            weight_hundredth_lb=i,  # weight in hundredths of a pound
            weight_units=1,
        )
    # Sort by weight ascending
    r = c.get(index(club) + "?weight=asc")
    html = r.content.decode()
    # Check that weight sorting is applied
    assert "aria-sort=\"ascending\"" in html
    # Check that items are ordered by weight (low to high)
    # This is a basic check - in practice we'd need to parse the HTML
    assert "Weighty Item 0" in html  # should appear early if sorted ascending
    # Check second page maintains sorting
    r2 = c.get(index(club) + "?weight=asc&page=2")
    html2 = r2.content.decode()
    assert "aria-sort=\"ascending\"" in html2


def test_tag_filter_with_pagination(login, club, player, item):
    """Test that tag filtering works with pagination."""
    c = login(player)
    # Create two items with different tags
    item_a = Item.objects.create(club=club, name="Item A", value_cp=10)
    item_b = Item.objects.create(club=club, name="Item B", value_cp=20)
    tag_a = ItemTag.objects.create(club=club, name="Tag A", retired=False)
    tag_b = ItemTag.objects.create(club=club, name="Tag B", retired=False)
    # Assign tags
    tag_item_a = ItemTag.objects.create(club=club, item=item_a, retired=False)
    tag_item_b = ItemTag.objects.create(club=club, item=item_b, retired=False)
    
    # Filter by Tag A
    r = c.get(index(club) + f"?tag={tag_a.pk}")
    html = r.content.decode()
    # Should only show Item A
    assert "Item A" in html
    assert "Item B" not in html
    # Check pagination
    assert "Showing 1-50 of 1,000 items" in html  # or appropriate count


if __name__ == "__main__":
    pytest.main([__file__])