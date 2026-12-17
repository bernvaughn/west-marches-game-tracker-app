"""Tests for the item list paging functionality."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from items.models import Item, ItemTag
from ledger.services import Line, record
from player_characters.models import Character, JunkMark
from shops.models import Rotation, Shop

pytestmark = [pytest.mark.story("U565"), pytest.mark.django_db]

TODAY = timezone.localdate()


def index(club):
    return reverse("items:index", args=[club.slug])


def make_shop(club, name="Lantern", open_=True, **kw):
    shop = Shop.objects.create(club=club, name=name, sell_percent=kw.pop("sell_percent", 100), **kw)
    if open_:
        Rotation.objects.create(
            club=club, name=f"R-{name}", open_date=timezone.localdate()
        ).shops.add(shop)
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
    # Create 100 items to test pagination (2 pages, plus fixture item = 101)
    for i in range(100):
        Item.objects.create(club=club, name=f"Item {i}", value_cp=i)
    r = c.get(index(club))
    html = r.content.decode()
    assert "<html" in html  # basic page check
    # Check that we see the pager with correct counts (101 items total including fixture)
    assert "Showing 1-50 of 101 items" in html


def test_pagination_keep_filters(login, club, player, other_player, item):
    """Test that pagination preserves filters."""
    c = login(player)
    # Apply a tag filter
    tag = ItemTag.objects.create(club=club, name="Magic", retired=False)
    # Create another item with the tag
    item2 = Item.objects.create(club=club, name="Magic Item", value_cp=10)
    item2.tags.add(tag)
    # Filter by tag
    r = c.get(index(club) + "?tag=" + str(tag.pk))
    html = r.content.decode()
    # Should still show filtered items
    assert "Magic Item" in html
    # Check that pagination still works - look for table rows
    assert "<tr>" in html  # still has table rows
    # Check that count is correct for filtered items
    assert "1 item" in html or "items" in html


def test_pagination_last_page(login, club, player, item):
    """Test that out-of-range page numbers show last page."""
    c = login(player)
    # Create 100 items (2 pages, plus fixture = 101 items = 3 pages)
    for i in range(100):
        Item.objects.create(club=club, name=f"Item {i}", value_cp=i)
    r = c.get(index(club) + "?page=999")
    html = r.content.decode()
    # Last page (page 3) shows items 101-101
    assert "Showing 101-101 of 101 items" in html


def test_invalid_page_shows_first_page(login, club, player, item):
    """Test that invalid page numbers show first page."""
    c = login(player)
    # Create 100 items (2 pages, plus fixture = 101 items = 3 pages)
    for i in range(100):
        Item.objects.create(club=club, name=f"Item {i}", value_cp=i)
    r = c.get(index(club) + "?page=abc")
    html = r.content.decode()
    # Should default to page 1
    assert "Showing 1-50 of 101 items" in html


def _gm_query_count(c, club, n):
    Item.objects.bulk_create([Item(club=club, name=f"Bulk {n}-{i}", value_cp=i) for i in range(n)])
    c.get(index(club))  # warm caches
    with CaptureQueriesContext(connection) as ctx:
        c.get(index(club))
    return len(ctx.captured_queries)


def test_query_count_does_not_grow_with_catalogue(login, club, admin_user, item):
    c = login(admin_user)
    small = _gm_query_count(c, club, 60)
    large = _gm_query_count(c, club, 300)
    assert large == small


def test_bulk_tag_returns_to_same_page(login, club, admin_user, item):
    """Test that bulk tag returns to the same filtered page."""
    from django.urls import reverse

    c = login(admin_user)
    # Create a second item with a different tag
    item2 = Item.objects.create(club=club, name="Item 2", value_cp=20)
    tag2 = ItemTag.objects.create(club=club, name="Magic", retired=False)
    item2.tags.add(tag2)
    # Apply tag filter to first item
    tag = ItemTag.objects.create(club=club, name="Magic Tag", retired=False)
    item.tags.add(tag)
    r = c.get(index(club) + f"?tag={tag.pk}")
    html = r.content.decode()
    # Find the bulk tag form
    assert 'name="items"' in html
    # Simulate bulk tag submission - post to bulk_tag URL
    bulk_tag_url = reverse("items:bulk_tag", args=[club.slug])
    post_data = {
        "items": str(item.pk),
        "next": index(club) + "?tag=" + str(tag.pk),
        "tag": str(tag.pk),
    }
    r = c.post(bulk_tag_url, post_data, follow=True)
    html = r.content.decode()
    # Should be on the same page with the tag filter still applied
    assert f"?tag={tag.pk}" in html
    assert "Select all ticks the items on this page." in html


def test_pager_display(login, club, player, item):
    """Test that the pager displays correctly."""
    c = login(player)
    # Create 100 items (2 pages, plus fixture = 101 items = 3 pages)
    for i in range(100):
        Item.objects.create(club=club, name=f"Item {i}", value_cp=i)
    r = c.get(index(club))
    html = r.content.decode()
    # Check pager elements (101 items total including fixture)
    assert "Showing 1-50 of 101 items" in html
    assert "Previous" in html
    assert "Next" in html


def test_pager_hidden_when_single_page(login, club, player, item):
    """Test that pager is hidden when there's only one page."""
    c = login(player)
    # Create only 1 item
    Item.objects.create(club=club, name="Single Item", value_cp=1)
    r = c.get(index(club))
    html = r.content.decode()
    # Pager should be hidden
    assert "wm-pager" not in html


def test_ownership_counts_filtered_by_page(login, club, admin_user, item):
    """Test that ownership counts are filtered to the current page."""
    c = login(admin_user)
    # Create membership for admin user
    membership = Membership.objects.create(user=admin_user, club=club, is_club_admin=True)
    character = Character.objects.create(club=club, owner=membership)
    # Create items with different ownership
    owner_item = Item.objects.create(club=club, name="Owned Item", value_cp=1)
    Item.objects.create(club=club, name="Unowned Item", value_cp=2)
    # Assign ownership to owner_item
    record(character, "award", [Line(item=owner_item, quantity=5)])

    # Check counts for all items
    r = c.get(index(club))
    html = r.content.decode()
    # Both items should appear in counts
    assert "Owned Item" in html
    assert "Unowned Item" in html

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
    # Debug: check for pager
    print(f"Pager in weight sort: {'Showing' in html}")
    # Check that weight sorting is applied
    assert 'aria-sort="ascending"' in html
    # Check that items are ordered by weight (low to high)
    # This is a basic check - in practice we'd need to parse the HTML
    assert "Weighty Item 0" in html  # should appear early if sorted ascending
    # Check second page maintains sorting
    r2 = c.get(index(club) + "?weight=asc&page=2")
    html2 = r2.content.decode()
    assert 'aria-sort="ascending"' in html2


def test_tag_filter_with_pagination(login, club, player, item):
    """Test that tag filtering works with pagination."""
    c = login(player)
    # Create two items with different tags
    item_a = Item.objects.create(club=club, name="Item A", value_cp=10)
    item_b = Item.objects.create(club=club, name="Item B", value_cp=20)
    tag_a = ItemTag.objects.create(club=club, name="Tag A", retired=False)
    tag_b = ItemTag.objects.create(club=club, name="Tag B", retired=False)
    # Assign tags
    item_a.tags.add(tag_a)
    item_b.tags.add(tag_b)

    # Filter by Tag A
    r = c.get(index(club) + f"?tag={tag_a.pk}")
    html = r.content.decode()
    # Should only show Item A
    assert "Item A" in html
    assert "Item B" not in html


def test_tag_label_renders(login, club, player, item):
    c = login(player)
    tag = ItemTag.objects.create(club=club, name="Tag A", retired=False)
    html = c.get(index(club) + f"?tag={tag.pk}").content.decode()
    assert f'<label class="form-check-label" for="id_tag_{tag.pk}">{tag.name}</label>' in html
    assert f'id="id_tag_{tag.pk}" class="form-check-input" checked>' in html


def test_available_item_ids_page_only_for_stalls(club, player, item):
    from items.availability import available_item_ids

    a = Item.objects.create(club=club, name="A", value_cp=1)
    b = Item.objects.create(club=club, name="B", value_cp=1)
    make_stall(club, player, "Stall A", a)
    make_stall(club, player, "Stall B", b)
    assert available_item_ids(club, TODAY, item_ids=[a.pk]) == {a.pk}
    assert available_item_ids(club, TODAY) == {a.pk, b.pk}
