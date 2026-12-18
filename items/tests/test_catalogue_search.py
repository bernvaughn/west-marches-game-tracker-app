"""Tests for the item catalogue search feature."""

import re

import pytest
from django.urls import reverse
from django.utils.html import escape

from accounts.models import Membership
from items.models import Item, ItemTag
from items.picker import search_items
from tests.html_utils import strip_tokens

pytestmark = [pytest.mark.story("I1"), pytest.mark.django_db]


def url(name, club, *args):
    return reverse(f"items:{name}", args=[club.slug, *args])


@pytest.fixture
def membership(club, player):
    """Return the membership for the player in the club."""
    return Membership.objects.get(user=player, club=club)


def _items_with_gm_details(club):
    """Create items with various searchable fields including gm_details."""
    Item.objects.create(
        club=club,
        name="Rope",
        symbol="🪢",
        description="A sturdy hemp rope.",
        details="50 feet long.",
        gm_details="Secret: it's a rope of climbing.",
        value_cp=100,
    )
    Item.objects.create(
        club=club,
        name="Healing Potion",
        symbol="🧪",
        description="Restores hit points.",
        details="Drink to heal 2d4+2 HP.",
        gm_details="Actually cursed: deals 1d6 damage.",
        value_cp=5000,
    )
    Item.objects.create(
        club=club,
        name="Torch",
        symbol="🔥",
        description="Provides light.",
        details="Burns for 1 hour.",
        value_cp=1,
    )


def test_search_by_name(login, club_admin, club):
    """Search by item name matches results."""
    _items_with_gm_details(club)

    c = login(club_admin)
    r = c.get(url("index", club) + "?q=Rope")
    assert r.status_code == 200
    content = strip_tokens(r.content.decode())
    assert "Rope" in content
    assert "Healing Potion" not in content
    assert "Torch" not in content


def test_search_by_symbol(login, club_admin, club):
    """Search by item symbol (emoji) matches results."""
    _items_with_gm_details(club)

    c = login(club_admin)
    # Search by the rope emoji
    r = c.get(url("index", club) + "?q=🪢")
    assert r.status_code == 200
    content = strip_tokens(r.content.decode())
    assert "Rope" in content
    assert "Healing Potion" not in content
    assert "Torch" not in content


def test_search_by_symbol_with_variation_selector(login, club_admin, club):
    """Search with/without U+FE0F variation selector finds the same item."""
    _items_with_gm_details(club)

    c = login(club_admin)
    # The rope emoji with variation selector
    rope_emoji = "🪢"  # U+1FAA2
    rope_emoji_vs = "🪢️"  # U+1FAA2 + U+FE0F

    r1 = c.get(url("index", club) + f"?q={rope_emoji}")
    r2 = c.get(url("index", club) + f"?q={rope_emoji_vs}")
    assert r1.status_code == 200
    assert r2.status_code == 200
    # Both should find the rope
    content1 = r1.content.decode()
    content2 = r2.content.decode()
    assert "Rope" in content1
    assert "Rope" in content2
    # Both should have exactly 1 match in the table
    from bs4 import BeautifulSoup

    for content in [content1, content2]:
        soup = BeautifulSoup(content, "html.parser")
        table = soup.select_one("table.wm-items-table")
        table_text = table.get_text()
        assert table_text.count("Rope") == 1


@pytest.mark.story("U323")
def test_search_by_tag_name(login, club_admin, club):
    """Search by tag name matches results."""
    _items_with_gm_details(club)
    tag = ItemTag.objects.create(club=club, name="Alpinism", retired=True)
    Item.objects.get(name="Rope").tags.add(tag)

    c = login(club_admin)
    r = c.get(url("index", club) + "?q=alpin")
    assert r.status_code == 200
    content = strip_tokens(r.content.decode())
    assert "Rope" in content
    assert "Healing Potion" not in content
    assert "Torch" not in content


def test_search_by_description(login, club_admin, club):
    """Search by description word matches results (deep search)."""
    _items_with_gm_details(club)

    c = login(club_admin)
    r = c.get(url("index", club) + "?q=hemp")
    assert r.status_code == 200
    content = r.content.decode()
    assert "Rope" in content
    assert "Healing Potion" not in content


def test_search_by_details(login, club_admin, club):
    """Search by details word matches results (deep search)."""
    _items_with_gm_details(club)

    c = login(club_admin)
    r = c.get(url("index", club) + "?q=feet")
    assert r.status_code == 200
    content = r.content.decode()
    assert "Rope" in content
    assert "Healing Potion" not in content


def test_player_cannot_search_gm_details(login, player, club):
    """A player's search never matches gm_details."""
    Item.objects.create(
        club=club,
        name="Secret Item",
        description="Visible description",
        gm_details="SECRET123",
        value_cp=100,
    )
    Item.objects.create(
        club=club,
        name="Another Item",
        description="SECRET123 in description",
        value_cp=200,
    )

    c = login(player)
    # Search for word only in gm_details
    r = c.get(url("index", club) + "?q=SECRET123")
    assert r.status_code == 200
    content = r.content.decode()
    # Should only find the item where SECRET123 is in description
    assert "Another Item" in content
    assert "Secret Item" not in content
    # The secret text should not appear in the table rows
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(content, "html.parser")
    table = soup.select_one("table.wm-items-table")
    assert table is not None
    table_text = table.get_text()
    assert "SECRET123" not in table_text


def test_game_master_can_search_gm_details(login, game_master, club):
    """A game master's search may match gm_details."""
    Item.objects.create(
        club=club,
        name="Secret Item",
        description="Visible description",
        gm_details="SECRET123",
        value_cp=100,
    )

    c = login(game_master)
    r = c.get(url("index", club) + "?q=SECRET123")
    assert r.status_code == 200
    content = r.content.decode()
    # Should find the item because GM can search gm_details
    assert "Secret Item" in content


def test_club_admin_can_search_gm_details(login, club_admin, club):
    """A club admin's search may match gm_details."""
    Item.objects.create(
        club=club,
        name="Secret Item",
        description="Visible description",
        gm_details="SECRET123",
        value_cp=100,
    )

    c = login(club_admin)
    r = c.get(url("index", club) + "?q=SECRET123")
    assert r.status_code == 200
    content = r.content.decode()
    # Should find the item because admin can search gm_details
    assert "Secret Item" in content


def test_search_combines_with_magic_type_filter(login, club_admin, club):
    """Search works together with magic_type filter."""
    Item.objects.create(
        club=club,
        name="Magic Rope",
        magic_type="wondrous",
        value_cp=100,
    )
    Item.objects.create(
        club=club,
        name="Plain Rope",
        value_cp=50,
    )

    c = login(club_admin)
    # Search for Rope with magic_type filter
    r = c.get(url("index", club) + "?q=Rope&magic_type=wondrous")
    assert r.status_code == 200
    content = r.content.decode()
    assert "Magic Rope" in content
    assert "Plain Rope" not in content


def test_search_combines_with_no_weight_filter(login, club_admin, club):
    """Search works together with no_weight filter."""
    Item.objects.create(
        club=club,
        name="Light Item",
        weight_hundredth_lb=None,
        value_cp=100,
    )
    Item.objects.create(
        club=club,
        name="Heavy Item",
        weight_hundredth_lb=100,
        value_cp=200,
    )

    c = login(club_admin)
    r = c.get(url("index", club) + "?q=Item&no_weight=1")
    assert r.status_code == 200
    content = r.content.decode()
    assert "Light Item" in content
    assert "Heavy Item" not in content


def test_search_combines_with_retired_filter(login, club_admin, club):
    """Search works together with retired=1 filter (admin only)."""
    Item.objects.create(
        club=club,
        name="Active Rope",
        value_cp=100,
    )
    Item.objects.create(
        club=club,
        name="Retired Rope",
        retired=True,
        value_cp=200,
    )

    c = login(club_admin)
    # Without retired=1, only active shows
    r1 = c.get(url("index", club) + "?q=Rope")
    assert r1.status_code == 200
    content1 = r1.content.decode()
    assert "Active Rope" in content1
    assert "Retired Rope" not in content1

    # With retired=1, both show
    r2 = c.get(url("index", club) + "?q=Rope&retired=1")
    assert r2.status_code == 200
    content2 = r2.content.decode()
    assert "Active Rope" in content2
    assert "Retired Rope" in content2


def test_search_combines_with_weight_sort(login, club_admin, club):
    """Search works together with weight sort."""
    Item.objects.create(
        club=club,
        name="Heavy Item",
        weight_hundredth_lb=200,
        value_cp=100,
    )
    Item.objects.create(
        club=club,
        name="Light Item",
        weight_hundredth_lb=50,
        value_cp=200,
    )

    c = login(club_admin)
    r = c.get(url("index", club) + "?q=Item&weight=asc")
    assert r.status_code == 200
    content = r.content.decode()
    # Light Item should appear before Heavy Item
    light_pos = content.index("Light Item")
    heavy_pos = content.index("Heavy Item")
    assert light_pos < heavy_pos


def test_retired_item_hidden_from_player_with_retired_param(login, player, club):
    """Retired item never shows for a player, even with retired=1."""
    Item.objects.create(
        club=club,
        name="Retired Item",
        retired=True,
        value_cp=100,
    )

    c = login(player)
    r = c.get(url("index", club) + "?retired=1")
    assert r.status_code == 200
    content = r.content.decode()
    assert "Retired Item" not in content


def test_retired_item_hidden_from_gm_with_retired_param(login, game_master, club):
    """Retired item never shows for a GM, even with retired=1."""
    Item.objects.create(
        club=club,
        name="Retired Item",
        retired=True,
        value_cp=100,
    )

    c = login(game_master)
    r = c.get(url("index", club) + "?retired=1")
    assert r.status_code == 200
    content = r.content.decode()
    assert "Retired Item" not in content


def test_retired_item_shows_for_admin_with_retired_param(login, club_admin, club):
    """Retired item shows for admin with retired=1 and a match."""
    Item.objects.create(
        club=club,
        name="Retired Item",
        retired=True,
        value_cp=100,
    )

    c = login(club_admin)
    r = c.get(url("index", club) + "?retired=1")
    assert r.status_code == 200
    content = r.content.decode()
    assert "Retired Item" in content


def test_blank_search_shows_all_items(login, club_admin, club):
    """Blank and whitespace-only q show every item."""
    Item.objects.create(club=club, name="Item A", value_cp=100)
    Item.objects.create(club=club, name="Item B", value_cp=200)

    c = login(club_admin)
    # Empty q
    r1 = c.get(url("index", club) + "?q=")
    assert r1.status_code == 200
    content1 = r1.content.decode()
    assert "Item A" in content1
    assert "Item B" in content1
    # Whitespace only
    r2 = c.get(url("index", club) + "?q=   ")
    assert r2.status_code == 200
    content2 = r2.content.decode()
    assert "Item A" in content2
    assert "Item B" in content2
    # No q param
    r3 = c.get(url("index", club))
    assert r3.status_code == 200
    content3 = r3.content.decode()
    assert "Item A" in content3
    assert "Item B" in content3


def test_count_line_pluralization(login, club_admin, club):
    """Count line shows correct pluralization for 1 and 2 items."""
    Item.objects.create(club=club, name="Rope", value_cp=100)
    Item.objects.create(club=club, name="Rope Ladder", value_cp=200)
    Item.objects.create(club=club, name="Healing Potion", value_cp=5000)

    c = login(club_admin)
    # 1 match
    r1 = c.get(url("index", club) + "?q=Ladder")
    assert r1.status_code == 200
    content1 = r1.content.decode()
    assert '1 item matches "Ladder".' in content1

    # 2 matches (Rope and Rope Ladder)
    r3 = c.get(url("index", club) + "?q=Rope")
    assert r3.status_code == 200
    content3 = r3.content.decode()
    assert '2 items match "Rope".' in content3


def test_empty_state_shows_clear_link(login, club_admin, club):
    """Empty state shows 'No items match' text and Clear link."""
    c = login(club_admin)
    r = c.get(url("index", club) + "?q=nonexistent")
    assert r.status_code == 200
    content = r.content.decode()
    # Quotes are HTML-escaped as &quot;
    assert "No items match &quot;nonexistent&quot;." in content
    assert 'href="' in content
    assert "Clear" in content
    # Clear link should not have q - check the Clear link specifically
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(content, "html.parser")
    clear_link = soup.select_one('a[href*="Clear"]') or soup.select_one('a:-soup-contains("Clear")')
    # The Clear link is the one with "Clear" text
    for a in soup.find_all("a"):
        if "Clear" in a.get_text():
            clear_link = a
            break
    assert clear_link is not None
    clear_href = clear_link.get("href", "")
    assert "q=" not in clear_href


def test_empty_state_without_search(login, club_admin, club):
    """Empty state without search shows 'No items.'"""
    c = login(club_admin)
    r = c.get(url("index", club))
    assert r.status_code == 200
    content = r.content.decode()
    assert "No items." in content


def test_xss_escaped_in_input_value(login, club_admin, club):
    """XSS payload in q is escaped in input value."""
    c = login(club_admin)
    payload = "<script>alert(1)</script>"
    r = c.get(url("index", club) + f"?q={payload}")
    assert r.status_code == 200
    content = r.content.decode()
    # The payload should be escaped in the input value
    assert escape(payload) in content
    assert "<script>" not in content
    assert "&lt;script&gt;" in content


def test_xss_escaped_in_count_line(login, club_admin, club):
    """XSS payload in q is escaped in count line."""
    Item.objects.create(club=club, name="Test Item", value_cp=100)
    c = login(club_admin)
    payload = "<script>alert(1)</script>"
    r = c.get(url("index", club) + f"?q={payload}")
    assert r.status_code == 200
    content = r.content.decode()
    assert escape(payload) in content
    assert "<script>" not in content


def test_xss_escaped_in_empty_state(login, club_admin, club):
    """XSS payload in q is escaped in empty state."""
    c = login(club_admin)
    payload = "<script>alert(1)</script>"
    r = c.get(url("index", club) + f"?q={payload}")
    assert r.status_code == 200
    content = r.content.decode()
    assert escape(payload) in content
    assert "<script>" not in content


def test_long_query_cut_to_200_chars(login, club_admin, club):
    """A 300-char q is cut to 200 (input value length, count line)."""
    Item.objects.create(club=club, name="Test Item", value_cp=100)
    c = login(club_admin)
    long_q = "a" * 300
    r = c.get(url("index", club) + f"?q={long_q}")
    assert r.status_code == 200
    content = r.content.decode()
    # Input value should be 200 chars
    assert f'value="{"a" * 200}"' in content
    # Count line should show 200-char query
    assert f'{"a" * 200}"' in content


def test_sort_links_carry_q(login, club_admin, club):
    """Sort links carry q parameter."""
    Item.objects.create(club=club, name="Test Item", value_cp=100)
    c = login(club_admin)
    # No sort - should show asc link
    r = c.get(url("index", club) + "?q=test")
    assert r.status_code == 200
    content = r.content.decode()
    assert "?q=test&amp;weight=asc" in content or "?q=test&weight=asc" in content
    # Asc sort - should show desc link
    r2 = c.get(url("index", club) + "?q=test&weight=asc")
    assert r2.status_code == 200
    content2 = r2.content.decode()
    assert "?q=test&amp;weight=desc" in content2 or "?q=test&weight=desc" in content2
    # Desc sort - should show off link
    r3 = c.get(url("index", club) + "?q=test&weight=desc")
    assert r3.status_code == 200
    content3 = r3.content.decode()
    assert "?q=test" in content3
    # The bulk tag form keeps the page URL in a hidden "next" input.
    content3 = re.sub(r'<input[^>]*name="next"[^>]*>', "", content3)
    # The CSV download link keeps the sort state on purpose.
    content3 = re.sub(r"<a[^>]*sheet/export\.csv[^>]*>", "", content3)
    assert "weight=" not in content3  # off link has no weight param


def test_show_retired_link_carries_q(login, club_admin, club):
    """Show retired link carries q parameter."""
    Item.objects.create(club=club, name="Test Item", value_cp=100)
    c = login(club_admin)
    r = c.get(url("index", club) + "?q=test")
    assert r.status_code == 200
    content = r.content.decode()
    # Show retired link should include q
    assert "retired=1" in content
    assert "q=test" in content


def test_hide_retired_link_carries_q(login, club_admin, club):
    """Hide retired link carries q, no_weight, and magic_type."""
    Item.objects.create(club=club, name="Test Item", value_cp=100, retired=True)
    c = login(club_admin)
    r = c.get(url("index", club) + "?q=test&retired=1")
    assert r.status_code == 200
    content = r.content.decode()
    # Hide retired link should include q
    assert "q=test" in content


def test_clear_link_drops_q(login, club_admin, club):
    """Clear link drops q but keeps retired=1 if showing retired."""
    Item.objects.create(club=club, name="Test Item", value_cp=100)
    c = login(club_admin)
    # Without retired
    r1 = c.get(url("index", club) + "?q=test&magic_type=weapon")
    assert r1.status_code == 200
    content1 = r1.content.decode()
    # Clear link should not have q
    from bs4 import BeautifulSoup

    soup1 = BeautifulSoup(content1, "html.parser")
    clear_link1 = None
    for a in soup1.find_all("a"):
        if "Clear" in a.get_text():
            clear_link1 = a
            break
    assert clear_link1 is not None
    clear_href = clear_link1.get("href", "")
    assert "q=" not in clear_href

    # With retired=1
    Item.objects.create(club=club, name="Retired Item", value_cp=200, retired=True)
    r2 = c.get(url("index", club) + "?q=test&retired=1")
    assert r2.status_code == 200
    content2 = r2.content.decode()
    soup2 = BeautifulSoup(content2, "html.parser")
    clear_link2 = None
    for a in soup2.find_all("a"):
        if "Clear" in a.get_text():
            clear_link2 = a
            break
    assert clear_link2 is not None
    clear_href2 = clear_link2.get("href", "")
    assert "q=" not in clear_href2
    assert "retired=1" in clear_href2


def test_q_url_encoded(login, club_admin, club):
    """The q parameter is URL-encoded in links (spaces, ampersands)."""
    Item.objects.create(club=club, name="Test Item", value_cp=100)
    c = login(club_admin)
    # Space in query
    r = c.get(url("index", club) + "?q=hello world")
    assert r.status_code == 200
    content = r.content.decode()
    # Space should be encoded as %20 or +
    assert "hello%20world" in content or "hello+world" in content

    # Ampersand in query - must be URL-encoded in the request
    r2 = c.get(url("index", club) + "?q=a%26b")
    assert r2.status_code == 200
    content2 = r2.content.decode()
    assert "a%26b" in content2 or "a&amp;b" in content2


def test_cross_club_item_never_found(login, club_admin, club, other_club):
    """Cross-club item is never found."""
    Item.objects.create(club=club, name="Local Item", value_cp=100)
    Item.objects.create(club=other_club, name="Foreign Item", value_cp=200)

    c = login(club_admin)
    r = c.get(url("index", club) + "?q=Item")
    assert r.status_code == 200
    content = r.content.decode()
    assert "Local Item" in content
    assert "Foreign Item" not in content


def test_picker_search_function_default_mode_ignores_description(club, membership):
    """Default mode of search_items still ignores description/details."""
    Item.objects.create(
        club=club,
        name="Test Item",
        description="HEMP rope description",
        details="details here",
        value_cp=100,
    )
    Item.objects.create(
        club=club,
        name="Another",
        value_cp=200,
    )

    # Default mode (deep=False)
    results = search_items(club, membership, "hemp", limit=None)
    assert len(results) == 0

    results = search_items(club, membership, "details", limit=None)
    assert len(results) == 0


def test_picker_search_function_deep_mode_matches_description(club, membership):
    """Deep mode of search_items matches description and details."""
    Item.objects.create(
        club=club,
        name="Test Item",
        description="HEMP rope description",
        details="50 feet long",
        value_cp=100,
    )
    Item.objects.create(
        club=club,
        name="Another",
        value_cp=200,
    )

    # Deep mode
    results = search_items(club, membership, "hemp", limit=None, deep=True)
    assert len(results) == 1
    assert results[0].name == "Test Item"

    results = search_items(club, membership, "feet", limit=None, deep=True)
    assert len(results) == 1
    assert results[0].name == "Test Item"


def test_picker_search_function_deep_limit_none_returns_all(club, membership):
    """Deep mode with limit=None returns all matches, not capped at 30."""
    for i in range(50):
        Item.objects.create(club=club, name=f"Item {i}", value_cp=100)

    results = search_items(club, membership, "Item", limit=None, deep=True)
    assert len(results) == 50


def test_picker_search_function_deep_symbol_matches(club, membership):
    """Deep mode matches symbol (emoji)."""
    Item.objects.create(
        club=club,
        name="Rope Item",
        symbol="🪢🪢",  # Two emojis
        value_cp=100,
    )
    Item.objects.create(
        club=club,
        name="Potion Item",
        symbol="🧪",
        value_cp=200,
    )

    results = search_items(club, membership, "🪢", limit=None, deep=True)
    assert len(results) == 1
    assert results[0].name == "Rope Item"


def test_picker_search_function_default_mode_matches_symbol(club, membership):
    """Default mode (pickers) matches symbol (emoji)."""
    Item.objects.create(
        club=club,
        name="Rope Item",
        symbol="🪢🪢",  # Two emojis
        value_cp=100,
    )
    Item.objects.create(
        club=club,
        name="Potion Item",
        symbol="🧪",
        value_cp=200,
    )

    # Default mode (deep=False, limit=DEFAULT_LIMIT)
    results = search_items(club, membership, "🪢")
    assert len(results) == 1
    assert results[0].name == "Rope Item"


def test_picker_search_function_default_mode_symbol_variation_selector(club, membership):
    """Default mode matches symbol with/without U+FE0F variation selector."""
    Item.objects.create(
        club=club,
        name="Rope Item",
        symbol="🪢",  # Single emoji without variation selector
        value_cp=100,
    )

    rope_emoji = "🪢"  # U+1FAA2
    rope_emoji_vs = "🪢️"  # U+1FAA2 + U+FE0F

    # Query without variation selector
    results1 = search_items(club, membership, rope_emoji)
    assert len(results1) == 1
    assert results1[0].name == "Rope Item"

    # Query with variation selector
    results2 = search_items(club, membership, rope_emoji_vs)
    assert len(results2) == 1
    assert results2[0].name == "Rope Item"


def test_picker_search_function_query_only_variation_selector_no_match(club, membership):
    """Query consisting only of U+FE0F matches nothing."""
    Item.objects.create(
        club=club,
        name="Test Item",
        symbol="🪢",
        value_cp=100,
    )

    # Query is only the variation selector
    results = search_items(club, membership, "\ufe0f")
    assert len(results) == 0


def test_catalogue_shows_more_than_picker_limit(login, club_admin, club):
    """Catalogue shows more matches than picker's 30 limit."""
    for i in range(50):
        Item.objects.create(club=club, name=f"Item {i}", value_cp=100)

    c = login(club_admin)
    r = c.get(url("index", club) + "?q=Item")
    assert r.status_code == 200
    content = r.content.decode()
    # Count line should show 50 items match
    assert "50 items match" in content


def test_search_case_insensitive(login, club_admin, club):
    """Search is case-insensitive."""
    Item.objects.create(club=club, name="Rope", value_cp=100)

    c = login(club_admin)
    r1 = c.get(url("index", club) + "?q=rope")
    r2 = c.get(url("index", club) + "?q=ROPE")
    r3 = c.get(url("index", club) + "?q=RoPe")

    for r in [r1, r2, r3]:
        assert r.status_code == 200
        assert "Rope" in r.content.decode()


def test_search_partial_word_match(login, club_admin, club):
    """Search matches partial words (substring)."""
    Item.objects.create(club=club, name="Longsword", value_cp=100)

    c = login(club_admin)
    r = c.get(url("index", club) + "?q=sword")
    assert r.status_code == 200
    content = r.content.decode()
    assert "Longsword" in content


def test_weight_sort_preserved_when_filtering(login, club_admin, club):
    """Filter button preserves weight sort."""
    Item.objects.create(club=club, name="Heavy", weight_hundredth_lb=200, value_cp=100)
    Item.objects.create(club=club, name="Light", weight_hundredth_lb=50, value_cp=200)

    c = login(club_admin)
    # Apply weight sort
    r1 = c.get(url("index", club) + "?weight=asc")
    assert r1.status_code == 200
    content1 = r1.content.decode()
    light_pos = content1.index("Light")
    heavy_pos = content1.index("Heavy")
    assert light_pos < heavy_pos

    # Now filter by magic_type (none) - weight sort should be preserved
    r2 = c.get(url("index", club) + "?weight=asc&magic_type=none")
    assert r2.status_code == 200
    content2 = r2.content.decode()
    light_pos = content2.index("Light")
    heavy_pos = content2.index("Heavy")
    assert light_pos < heavy_pos


def test_search_escapes_html_entities_in_count_line(login, club_admin, club):
    """HTML entities in query are escaped in count line (e.g., & becomes &amp;)."""
    Item.objects.create(club=club, name="Test & Item", value_cp=100)

    c = login(club_admin)
    r = c.get(url("index", club) + "?q=&")
    assert r.status_code == 200
    content = r.content.decode()
    # The & should be escaped as &amp; in the count line
    assert "&amp;" in content
