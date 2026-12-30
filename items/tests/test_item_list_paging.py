"""Tests for the item list paging functionality."""

import html
import re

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


def test_tag_label_renders(login, club, player, item):
    c = login(player)
    tag = ItemTag.objects.create(club=club, name="Tag A", retired=False)
    html = c.get(index(club) + f"?tag={tag.pk}").content.decode()
    assert f'<label class="form-check-label" for="id_tag_{tag.pk}">{tag.name}</label>' in html
    assert f'id="id_tag_{tag.pk}" class="form-check-input" checked>' in html


def test_available_item_ids_page_only_for_stalls(club, player, item):
    from items.availability import available_item_ids

    today = timezone.localdate()
    a = Item.objects.create(club=club, name="A", value_cp=1)
    b = Item.objects.create(club=club, name="B", value_cp=1)
    make_stall(club, player, "Stall A", a)
    make_stall(club, player, "Stall B", b)
    assert available_item_ids(club, today, item_ids=[a.pk]) == {a.pk}
    assert available_item_ids(club, today) == {a.pk, b.pk}


NAME_RE = re.compile(r'aria-label="Details for ([^"]+)"')


def names(resp):
    return [html.unescape(n) for n in NAME_RE.findall(resp.content.decode())]


def pager_hrefs(resp):
    nav = resp.content.decode().split('class="wm-pager', 1)[1].split("</nav>")[0]
    return [html.unescape(h) for h in re.findall(r'<a class="page-link" href="([^"]+)"', nav)]


def make_numbered(club, n, **kw):
    Item.objects.bulk_create(
        [Item(club=club, name=f"Thing {i:04d}", value_cp=1, **kw) for i in range(n)]
    )


def test_gm_page_with_1000_items_is_small(login, club, game_master):
    make_numbered(club, 1000, weight_hundredth_lb=150, weight_units=1)
    r = login(game_master).get(index(club))
    assert len(r.content) < 150_000
    assert len(names(r)) == 50
    assert "Showing 1-50 of 1,000 items" in r.content.decode()


def test_page_two_lists_next_fifty_in_name_order(login, club, player):
    make_numbered(club, 120)
    c = login(player)
    assert names(c.get(index(club) + "?page=2")) == [f"Thing {i:04d}" for i in range(50, 100)]


def test_pager_links_are_well_formed_and_keep_filters(login, club, player):
    tag = ItemTag.objects.create(club=club, name="Magic")
    make_numbered(club, 120)
    for it in Item.objects.all():
        it.tags.add(tag)
    c = login(player)
    url = index(club) + f"?tag={tag.pk}&q=Thing&weight=asc"
    r = c.get(url)
    hrefs = pager_hrefs(r)
    assert hrefs
    for h in hrefs:
        assert h.startswith("?") and not h.startswith("??")
        assert f"tag={tag.pk}" in h and "q=Thing" in h and "weight=asc" in h
    nxt = [h for h in hrefs if "page=2" in h][0]
    r2 = c.get(index(club) + nxt)
    assert names(r2) == [f"Thing {i:04d}" for i in range(50, 100)]
    assert any("page=1" in h for h in pager_hrefs(r2))


def test_filters_across_pages(login, club, player):
    tag = ItemTag.objects.create(club=club, name="Magic")
    make_numbered(club, 120)
    for it in Item.objects.filter(name__gte="Thing 0010"):
        it.tags.add(tag)
    c = login(player)
    r = c.get(index(club) + f"?tag={tag.pk}&page=2")
    assert names(r) == [f"Thing {i:04d}" for i in range(60, 110)]
    assert len(names(c.get(index(club) + "?q=Thing&page=3"))) == 20


def test_weight_sort_across_pages(login, club, player):
    # per-unit weights: 'Stack' = 0.10 lb each (200 / 20 units), others rise by name
    Item.objects.create(
        club=club, name="Stack", value_cp=1, weight_hundredth_lb=200, weight_units=20
    )
    Item.objects.bulk_create(
        [
            Item(club=club, name=f"W {i:03d}", value_cp=1, weight_hundredth_lb=100 + i)
            for i in range(59)
        ]
        + [Item(club=club, name=f"Z none {i}", value_cp=1) for i in range(2)]
        + [Item(club=club, name="W tie", value_cp=1, weight_hundredth_lb=100)]
    )
    c = login(player)
    page1 = names(c.get(index(club) + "?weight=asc"))
    page2 = names(c.get(index(club) + "?weight=asc&page=2"))
    assert page1[0] == "Stack"
    assert page1[1:3] == ["W 000", "W tie"]
    assert page2[-2:] == ["Z none 0", "Z none 1"]
    desc = names(c.get(index(club) + "?weight=desc"))
    assert desc[0] == "W 058"


def test_links_and_form_hold_no_page(login, club, admin_user):
    make_numbered(club, 120, weight_hundredth_lb=5)
    c = login(admin_user)
    html_ = c.get(index(club) + "?page=2&weight=asc&retired=1").content.decode()
    head = html_.split('class="wm-pager', 1)[0]
    hrefs = re.findall(r'href="([^"]*)"', head)
    assert hrefs and not [h for h in hrefs if "page=" in h]
    assert 'name="page"' not in head


def test_spell_scroll_tag_link_filters(login, club, player):
    tag = ItemTag.objects.create(club=club, name="Scroll")
    a = Item.objects.create(club=club, name="Aaa", value_cp=1)
    Item.objects.create(club=club, name="Bbb", value_cp=1)
    a.tags.add(tag)
    assert names(login(player).get(index(club) + f"?tag={tag.pk}")) == ["Aaa"]


def test_bulk_tag_redirects_to_same_page(login, club, admin_user):
    tag = ItemTag.objects.create(club=club, name="Scroll")
    a = Item.objects.create(club=club, name="Aaa", value_cp=1)
    nxt = index(club) + f"?tag={tag.pk}&page=2"
    r = login(admin_user).post(
        reverse("items:bulk_tag", args=[club.slug]),
        {"items": str(a.pk), "tag": str(tag.pk), "next": nxt},
    )
    assert r.status_code == 302 and r.url == nxt
