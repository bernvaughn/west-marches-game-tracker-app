"""Tests for the item picker search and components."""

import pytest
from django.urls import reverse

from accounts.models import Membership
from items.models import Item, ItemTag, RecentItemPick
from items.picker import record_pick, search_items
from items.tests.factories import make_coin_bag, make_enchantment, make_generated_item
from items.widgets import ItemPickerWidget
from tests.html_utils import visible_text

pytestmark = [pytest.mark.django_db]


@pytest.fixture
def membership(club, player):
    """Return the membership for the player in the club."""
    return Membership.objects.get(user=player, club=club)


def url(name, club, *args):
    return reverse(f"items:{name}", args=[club.slug, *args])


def test_search_by_name(login, club_admin, club, item):
    """Search by item name matches results."""
    Item.objects.create(club=club, name="Healing Potion", value_cp=5000)
    Item.objects.create(club=club, name="Mana Potion", value_cp=3000)
    Item.objects.create(club=club, name="Rope", value_cp=100)

    c = login(club_admin)
    r = c.get(url("picker_search", club) + "?q=Potion")
    assert r.status_code == 200
    content = visible_text(r)
    assert "Healing Potion" in content
    assert "Mana Potion" in content
    assert "Rope" not in content


def test_search_by_magic_type(login, club_admin, club):
    """Search by magic item type matches results."""
    Item.objects.create(club=club, name="Magic Sword", magic_type="weapon", value_cp=10000)
    Item.objects.create(club=club, name="Magic Shield", magic_type="armor", value_cp=8000)
    Item.objects.create(club=club, name="Plain Sword", value_cp=500)

    c = login(club_admin)
    r = c.get(url("picker_search", club) + "?q=weapon")
    assert r.status_code == 200
    content = r.content.decode()
    assert "Magic Sword" in content
    assert "Magic Shield" not in content
    assert "Plain Sword" not in content


@pytest.mark.story("U323")
def test_search_matches_tag_name(club, membership):
    tag = ItemTag.objects.create(club=club, name="Fire-Forged")
    fire = Item.objects.create(club=club, name="Sword", value_cp=10)
    Item.objects.create(club=club, name="Dagger", value_cp=10)
    fire.tags.add(tag)
    assert list(search_items(club, membership, "fire")) == [fire]
    assert list(search_items(club, membership, "FORGED")) == [fire]


@pytest.mark.story("U323")
def test_search_matches_retired_tag(club, membership):
    tag = ItemTag.objects.create(club=club, name="Smoldering", retired=True)
    item = Item.objects.create(club=club, name="Sword", value_cp=10)
    item.tags.add(tag)
    assert list(search_items(club, membership, "smolder")) == [item]


@pytest.mark.story("U323")
def test_search_one_char_word_skips_tags(club, membership):
    tag = ItemTag.objects.create(club=club, name="zeta")
    item = Item.objects.create(club=club, name="Sword", value_cp=10)
    item.tags.add(tag)
    assert list(search_items(club, membership, "z")) == []


@pytest.mark.story("U323")
def test_search_tag_is_club_scoped(club, other_club, membership):
    tag = ItemTag.objects.create(club=other_club, name="fire")
    other = Item.objects.create(club=other_club, name="Sword", value_cp=10)
    other.tags.add(tag)
    assert list(search_items(club, membership, "fire")) == []


@pytest.mark.story("U323")
def test_search_two_matching_tags_return_one_row(club, membership):
    item = Item.objects.create(club=club, name="Sword", value_cp=10)
    item.tags.add(
        ItemTag.objects.create(club=club, name="fire"),
        ItemTag.objects.create(club=club, name="fireproof"),
    )
    assert list(search_items(club, membership, "fire")) == [item]


def test_retired_items_hidden_by_default(login, club_admin, club):
    """Retired items are hidden unless the retired filter is explicitly requested."""
    Item.objects.create(club=club, name="Active Item", value_cp=100)
    Item.objects.create(club=club, name="Retired Item", value_cp=200, retired=True)

    c = login(club_admin)
    r = c.get(url("picker_search", club))
    assert r.status_code == 200
    content = r.content.decode()
    assert "Active Item" in content
    assert "Retired Item" not in content


def test_retired_items_shown_when_requested(login, club_admin, club):
    """Retired items are shown when retired=1 filter is passed."""
    Item.objects.create(club=club, name="Active Item", value_cp=100)
    Item.objects.create(club=club, name="Retired Item", value_cp=200, retired=True)

    c = login(club_admin)
    r = c.get(url("picker_search", club) + "?retired=1")
    assert r.status_code == 200
    content = r.content.decode()
    assert "Active Item" in content
    assert "Retired Item" in content


def test_club_scoping(login, club_admin, club, other_club):
    """Results are scoped to the current club; other clubs' items never appear."""
    Item.objects.create(club=club, name="Local Item", value_cp=100)
    Item.objects.create(club=other_club, name="Foreign Item", value_cp=200)

    c = login(club_admin)
    r = c.get(url("picker_search", club) + "?q=Item")
    assert r.status_code == 200
    content = r.content.decode()
    assert "Local Item" in content
    assert "Foreign Item" not in content


def test_recent_picks_sort_first(login, club_admin, club):
    """Recent picks sort before name matches."""
    from accounts.models import Membership

    admin_membership = Membership.objects.get(user=club_admin, club=club)

    Item.objects.create(club=club, name="Apple", value_cp=100)
    item_b = Item.objects.create(club=club, name="Banana", value_cp=200)
    Item.objects.create(club=club, name="Cherry", value_cp=300)

    # Record a recent pick for Banana using admin's membership
    record_pick(admin_membership, item_b)

    c = login(club_admin)
    r = c.get(url("picker_search", club) + "?q=")
    assert r.status_code == 200
    content = r.content.decode()

    # Banana should appear first due to recent pick
    banana_pos = content.index("Banana")
    apple_pos = content.index("Apple")
    cherry_pos = content.index("Cherry")
    assert banana_pos < apple_pos
    assert banana_pos < cherry_pos


def test_endpoint_returns_at_most_30_matches(login, club_admin, club):
    """Endpoint returns at most 30 matches."""
    for i in range(35):
        Item.objects.create(club=club, name=f"Item {i:02d}", value_cp=100)

    c = login(club_admin)
    r = c.get(url("picker_search", club) + "?q=Item")
    assert r.status_code == 200
    content = r.content.decode()

    # Count result buttons
    assert content.count('class="wm-item-picker-result"') <= 30


def test_no_js_fallback_shows_message_only(login, club_admin, club, item):
    """No-JavaScript fallback shows only the message, no select and no other item names."""
    # Create 5 extra items so the old fallback would have listed them all.
    for i in range(5):
        Item.objects.create(club=club, name=f"Other Item {i}", value_cp=100)

    widget = ItemPickerWidget(club=club)
    html = widget.render("item", item.pk, {"id": "item_picker"})

    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "html.parser")
    noscript = soup.select_one("noscript")
    assert noscript is not None
    assert "Turn on JavaScript to search for items" in noscript.get_text()
    assert noscript.select_one("select") is None
    assert noscript.select_one("option") is None
    # No other item name appears in the noscript block.
    noscript_text = noscript.get_text()
    for i in range(5):
        assert f"Other Item {i}" not in noscript_text


@pytest.mark.story("U566")
def test_search_results_show_rarity_and_tags(login, club_admin, club):
    """Picker search results show rarity, tags and value."""
    tag = ItemTag.objects.create(club=club, name="Glowing")
    item = Item.objects.create(club=club, name="Glowing Sword", value_cp=1500, rarity="rare")
    item.tags.add(tag)

    c = login(club_admin)
    r = c.get(url("picker_search", club) + "?q=Glowing")
    assert r.status_code == 200
    content = r.content.decode()
    assert "Glowing Sword" in content
    assert "Rare" in content
    assert "glowing" in content
    assert "15 gp" in content


@pytest.mark.story("U566")
def test_reshown_quest_form_keeps_chosen_items(club_admin_client, club):
    """After a validation error, chosen items come back with name, value, rarity and tags."""
    req_item = Item.objects.create(club=club, name="Wolf Pelt", value_cp=100, rarity="uncommon")
    req_tag = ItemTag.objects.create(club=club, name="Hairy")
    req_item.tags.add(req_tag)
    rew_item = Item.objects.create(club=club, name="Healing Potion", value_cp=5000, rarity="rare")
    rew_tag = ItemTag.objects.create(club=club, name="Magic")
    rew_item.tags.add(rew_tag)

    data = {
        "name": "",  # missing -> validation error
        "description": "Test",
        "req-TOTAL_FORMS": "1",
        "req-INITIAL_FORMS": "0",
        "req-MIN_NUM_FORMS": "0",
        "req-MAX_NUM_FORMS": "1000",
        "req-0-item": req_item.pk,
        "req-0-quantity": "2",
        "rew-TOTAL_FORMS": "1",
        "rew-INITIAL_FORMS": "0",
        "rew-MIN_NUM_FORMS": "0",
        "rew-MAX_NUM_FORMS": "1000",
        "rew-0-item": rew_item.pk,
        "rew-0-quantity": "1",
        "rew-0-coins_pp": "",
    }
    response = club_admin_client.post(reverse("quests:create", args=[club.slug]), data)
    assert response.status_code == 200

    html = response.content.decode()
    # Both chips show name, value, rarity and tag.
    assert "Wolf Pelt" in html
    assert "1 gp" in html
    assert "Uncommon" in html
    assert "hairy" in html
    assert "Healing Potion" in html
    assert "50 gp" in html
    assert "Rare" in html
    assert "magic" in html


def test_picker_search_requires_admin_or_gm(login, player, club_admin, club):
    """Picker search requires admin or GM permissions."""
    c = login(player)
    r = c.get(url("picker_search", club))
    assert r.status_code == 403

    c = login(club_admin)
    r = c.get(url("picker_search", club))
    assert r.status_code == 200


def test_search_function_directly(club, membership):
    """Test the search_items function directly."""
    Item.objects.create(club=club, name="Test Item", value_cp=100)
    Item.objects.create(club=club, name="Another", value_cp=200)

    results = search_items(club, membership, "Test")
    assert len(results) == 1
    assert results[0].name == "Test Item"


def test_search_function_respects_limit(club, membership):
    """Test that search_items respects the limit parameter."""
    for i in range(50):
        Item.objects.create(club=club, name=f"Item {i}", value_cp=100)

    results = search_items(club, membership, "Item", limit=10)
    assert len(results) == 10


def test_search_function_include_retired(club, membership):
    """Test that search_items respects include_retired parameter."""
    Item.objects.create(club=club, name="Active", value_cp=100)
    Item.objects.create(club=club, name="Retired", value_cp=200, retired=True)

    results = search_items(club, membership, "", include_retired=False)
    assert len(results) == 1
    assert results[0].name == "Active"

    results = search_items(club, membership, "", include_retired=True)
    assert len(results) == 2


def test_record_pick_creates_recent_pick(club, membership):
    """Test that record_pick creates a RecentItemPick."""
    item = Item.objects.create(club=club, name="Test", value_cp=100)

    record_pick(membership, item)

    assert RecentItemPick.objects.filter(membership=membership, item=item).exists()


def test_record_pick_updates_timestamp(club, membership):
    """Test that record_pick updates timestamp for existing pick."""
    from datetime import UTC
    from unittest.mock import patch

    from django.utils import timezone

    item = Item.objects.create(club=club, name="Test", value_cp=100)

    # Use a counter to generate increasing times, avoiding sleep and side_effect exhaustion
    call_count = [0]
    base_time = timezone.datetime(2026, 6, 15, 12, 0, 0, tzinfo=UTC)

    def mock_now():
        t = base_time.replace(second=call_count[0])
        call_count[0] += 1
        return t

    with patch("django.utils.timezone.now", side_effect=mock_now):
        record_pick(membership, item)
        first_pick = RecentItemPick.objects.get(membership=membership, item=item)
        first_time = first_pick.used_at

        record_pick(membership, item)
        second_pick = RecentItemPick.objects.get(membership=membership, item=item)

    assert second_pick.used_at > first_time
    assert RecentItemPick.objects.filter(membership=membership, item=item).count() == 1


def test_record_pick_trims_to_limit(club, membership):
    """Test that record_pick keeps only the last 10 picks."""
    for i in range(15):
        item = Item.objects.create(club=club, name=f"Item {i}", value_cp=100)
        record_pick(membership, item)

    picks = RecentItemPick.objects.filter(membership=membership).order_by("-used_at")
    assert picks.count() == 10
    # Most recent should be Item 14
    assert picks.first().item.name == "Item 14"
    # Oldest kept should be Item 5
    assert picks.last().item.name == "Item 5"


def test_picker_results_show_coin_range_for_coin_bag(login, club_admin, club):
    """Picker results show 'Coins: 5 gp to 50 gp' for a coin bag."""
    make_coin_bag(club, min_cp=500, max_cp=5000)
    c = login(club_admin)
    r = c.get(reverse("items:picker_search", args=[club.slug]) + "?q=Coin")
    assert r.status_code == 200
    content = r.content.decode()
    assert "Coin Bag" in content
    assert "5 gp to 50 gp" in content


def test_search_function_rarity_filter(club, membership):
    """Test that search_items respects rarity parameter."""
    Item.objects.create(club=club, name="Common Item", value_cp=100, rarity="common")
    Item.objects.create(club=club, name="Uncommon Item", value_cp=200, rarity="uncommon")
    Item.objects.create(club=club, name="Rare Item", value_cp=300, rarity="rare")

    results = search_items(club, membership, "", rarity="common")
    assert len(results) == 1
    assert results[0].name == "Common Item"

    results = search_items(club, membership, "", rarity="uncommon")
    assert len(results) == 1
    assert results[0].name == "Uncommon Item"


@pytest.fixture
def flagged_item(club):
    """Item flagged as not allowed as starting equipment."""
    return Item.objects.create(
        club=club, name="Flagged Item", value_cp=100, rarity="common", no_starting_equipment=True
    )


def test_search_function_allowed_as_starting_filters_flagged(club, membership, flagged_item):
    """Test that allowed_as_starting=True excludes flagged items."""
    Item.objects.create(club=club, name="Allowed Item", value_cp=100, rarity="common")

    results = search_items(club, membership, "", rarity="common", allowed_as_starting=True)
    names = {r.name for r in results}
    assert "Allowed Item" in names
    assert "Flagged Item" not in names

    results = search_items(club, membership, "", rarity="common", allowed_as_starting=False)
    names = {r.name for r in results}
    assert "Allowed Item" in names
    assert "Flagged Item" in names


def test_search_function_default_unchanged(club, membership):
    """Test that default search_items behavior is unchanged."""
    Item.objects.create(club=club, name="Item A", value_cp=100)
    Item.objects.create(club=club, name="Item B", value_cp=200)

    results = search_items(club, membership, "")
    assert len(results) == 2

    results = search_items(club, membership, "Item A")
    assert len(results) == 1
    assert results[0].name == "Item A"


def test_slot_option_form_accepts_generated_item(club, item):
    """SlotOptionForm accepts a generated item pk."""
    from items.forms import SlotOptionForm

    enchantment = make_enchantment(club, name_pattern="{base} +1")
    gen = make_generated_item(item, enchantment)

    container = Item.objects.create(club=club, name="Bag", value_cp=100)
    form = SlotOptionForm(
        data={"item": str(gen.pk), "qty_min": "1", "qty_max": "1", "weight": "1"},
        club=club,
        container=container,
    )
    assert form.is_valid(), form.errors


def test_slot_option_form_refuses_second_club_generated_item(club, other_club, item):
    """SlotOptionForm refuses another club's generated item pk."""
    from items.forms import SlotOptionForm

    base = Item.objects.create(club=other_club, name="Foreign Sword", value_cp=1500)
    enchantment = make_enchantment(other_club, name_pattern="{base} +1")
    gen = make_generated_item(base, enchantment)

    container = Item.objects.create(club=club, name="Bag", value_cp=100)
    form = SlotOptionForm(
        data={"item": str(gen.pk), "qty_min": "1", "qty_max": "1", "weight": "1"},
        club=club,
        container=container,
    )
    assert not form.is_valid()


@pytest.mark.story("U1456")
def test_no_match_tells_a_gm_to_ask_an_admin(login, game_master, club):
    r = login(game_master).get(url("picker_search", club) + "?q=zzzznothing")
    assert "Ask a club admin to add it." in visible_text(r)


@pytest.mark.story("U1456")
def test_no_match_does_not_tell_an_admin_to_ask(login, club_admin, club):
    r = login(club_admin).get(url("picker_search", club) + "?q=zzzznothing")
    text = visible_text(r)
    assert "No items match" in text
    assert "Ask a club admin" not in text
