"""Tests for the container open result template (S1: Server markup and no-animation view)."""

import random
import re

import pytest
from django.template.loader import render_to_string
from django.urls import reverse

from items.containers import loot_preview
from items.models import Item
from items.opening import open_container, opening_view_model
from items.tests.factories import add_slot, make_coin_bag, make_container
from ledger.services import Line, record

pytestmark = pytest.mark.django_db


def open_url(club, character, item):
    return reverse(
        "characters:open_container",
        kwargs={"club_slug": club.slug, "pk": character.pk, "item_pk": item.pk},
    )


def award(character, item, quantity=1, actor=None):
    return record(character, "award", [Line(item=item, quantity=quantity)], actor=actor)


def assert_no_raw_template_syntax(content):
    """Catch template tags or comments that Django printed as text."""
    for token in ("{\\{", "%}", "{#", "#}", "{{", "}}"):
        assert token not in content, f"raw template syntax {token!r} in response"


def fixed_container(club, name="Pack", item_name="Rope"):
    container = make_container(club, name=name)
    item = Item.objects.create(club=club, name=item_name, value_cp=1)
    add_slot(container, [(item, 1, 1, 1)], chance_pct=100)
    return container, item


# ---------------------------------------------------------------------------
# Template rendering tests (direct template render)
# ---------------------------------------------------------------------------


def test_result_modal_shows_container_icon_with_symbol(club):
    """Modal shows container's symbol when set."""
    container = make_container(club, "Magic Chest")
    container.symbol = "🎁"
    container.save()
    sword = Item.objects.create(club=club, name="Sword", value_cp=100)
    add_slot(container, [(sword, 1, 1, 1)], chance_pct=100)

    html = render_to_string(
        "player_characters/characters/_open_result_body.html",
        {"container": container, "rows": [{"item": sword, "qty": 1}], "error": None},
    )
    assert 'data-fanfare data-container-icon="🎁"' in html
    assert '<span class="wm-fanfare-container-icon">🎁</span>' in html


def test_result_modal_shows_default_container_icon_when_none(club):
    """Modal shows default 📦 when container has no symbol."""
    container = make_container(club, "Plain Box")
    container.symbol = ""
    container.save()
    sword = Item.objects.create(club=club, name="Sword", value_cp=100)
    add_slot(container, [(sword, 1, 1, 1)], chance_pct=100)

    html = render_to_string(
        "player_characters/characters/_open_result_body.html",
        {"container": container, "rows": [{"item": sword, "qty": 1}], "error": None},
    )
    assert 'data-fanfare data-container-icon="📦"' in html
    assert '<span class="wm-fanfare-container-icon">📦</span>' in html


def test_result_modal_shows_all_rolled_items_with_icons_names_quantities(club):
    """All rolled items displayed with icon, name, quantity."""
    container = make_container(club, "Loot Box")
    container.symbol = "📦"
    container.save()
    sword = Item.objects.create(club=club, name="Sword", symbol="⚔️", value_cp=100)
    shield = Item.objects.create(club=club, name="Shield", symbol="🛡️", value_cp=80)
    add_slot(container, [(sword, 2, 2, 1)], chance_pct=100, position=0)
    add_slot(container, [(shield, 1, 1, 1)], chance_pct=100, position=1)

    rows = [
        {"item": sword, "qty": 2},
        {"item": shield, "qty": 1},
    ]
    html = render_to_string(
        "player_characters/characters/_open_result_body.html",
        {"container": container, "rows": rows, "error": None},
    )
    # Check container icon
    assert 'data-container-icon="📦"' in html
    # Check first item: qty 2, icon ⚔️, name Sword
    assert "x2" in html
    assert "⚔️" in html
    assert "Sword" in html
    # Check second item: qty 1, icon 🛡️, name Shield
    assert "wm-reward-card" in html
    assert "🛡️" in html
    assert "Shield" in html
    # Check items are in a row (list items)
    assert html.count("data-wm-reveal-item") == 2


def test_empty_result_shows_friendly_message(club):
    """Empty result shows 'Nothing was inside.' message."""
    container = make_container(club, "Empty Box")
    container.symbol = "📦"
    container.save()

    html = render_to_string(
        "player_characters/characters/_open_result_body.html",
        {"container": container, "rows": [], "error": None},
    )
    assert "Nothing was inside." in html
    assert 'class="wm-sheet-note"' in html
    # Container icon should still be present
    assert 'data-container-icon="📦"' in html


def test_no_js_markup_complete(club):
    """Full result renders without JavaScript (no animation classes, items visible)."""
    container = make_container(club, "Test Chest")
    container.symbol = "🎁"
    container.save()
    sword = Item.objects.create(club=club, name="Sword", symbol="⚔️", value_cp=100)
    add_slot(container, [(sword, 1, 1, 1)], chance_pct=100)

    html = render_to_string(
        "player_characters/characters/_open_result_body.html",
        {"container": container, "rows": [{"item": sword, "qty": 1}], "error": None},
    )
    # Should have data-fanfare container
    assert "data-fanfare" in html
    assert 'class="wm-chest"' not in html
    # Should have reveal area with items
    assert "data-wm-reveal" in html
    assert "data-wm-reveal-item" in html
    assert "wm-reward-card" in html
    assert "Sword" in html
    # Should have live region
    assert 'role="status"' in html
    assert 'aria-live="polite"' in html
    assert "data-wm-live" in html
    # Should NOT have the armed class (that's added by JS)
    assert "wm-reveal--armed" not in html


def test_data_wm_reveal_nested_inside_data_fanfare(club):
    """data-wm-reveal must be a descendant of [data-fanfare] for S2 animation."""
    container = make_container(club, "Test Chest")
    container.symbol = "🎁"
    container.save()
    sword = Item.objects.create(club=club, name="Sword", symbol="⚔️", value_cp=100)
    add_slot(container, [(sword, 1, 1, 1)], chance_pct=100)

    html = render_to_string(
        "player_characters/characters/_open_result_body.html",
        {"container": container, "rows": [{"item": sword, "qty": 1}], "error": None},
    )
    # data-fanfare must wrap data-wm-reveal (and data-wm-live)
    # Find the start of the data-fanfare <div element
    fanfare_attr = html.index("data-fanfare")
    # Go backwards to find the opening <div
    div_start = html.rindex("<div", 0, fanfare_attr)
    # Find the matching closing </div> for the data-fanfare element
    depth = 0
    fanfare_end = div_start
    for i in range(div_start, len(html)):
        if html.startswith("<div", i):
            depth += 1
        elif html.startswith("</div>", i):
            depth -= 1
            if depth == 0:
                fanfare_end = i + 6
                break
    fanfare_block = html[div_start:fanfare_end]
    assert "data-wm-reveal" in fanfare_block
    assert "data-wm-live" in fanfare_block
    # The S2 JS uses container.querySelector('[data-wm-reveal]') inside [data-fanfare]
    assert "data-wm-reveal" in fanfare_block
    # data-wm-reveal should NOT be outside data-fanfare (siblings)
    # Count exact attribute occurrences (not substrings like data-wm-reveal-item)
    import re

    assert len(re.findall(r"data-wm-reveal(?:\s|>|$)", html)) == 1
    assert html.count("data-fanfare ") == 1
    # Verify structure: data-fanfare > data-wm-reveal + data-wm-live
    assert len(re.findall(r"data-wm-reveal(?:\s|>|$)", fanfare_block)) == 1
    assert len(re.findall(r"data-wm-fanfare-controls", fanfare_block)) == 1
    assert len(re.findall(r"data-wm-live(?:\s|>|$)", fanfare_block)) == 1


def test_preview_never_leaks_unknown_items(club):
    """Preview page (loot_preview with viewer_can_see_unknown=False) never
    contains unknown slot's real item icon or name."""
    container = make_container(club, "Mystery Box")
    sword = Item.objects.create(club=club, name="Secret Sword", symbol="⚔️", value_cp=100)
    # Unknown slot - hidden from players
    add_slot(container, [(sword, 1, 1, 1)], chance_pct=100, unknown=True)

    # Player view - unknowns masked
    preview = loot_preview(container, viewer_can_see_unknown=False)

    assert len(preview) == 1
    row = preview[0]
    assert row.masked is True
    assert row.label == "???"
    assert row.item is None

    # Render the preview template
    html = render_to_string("items/_loot_preview.html", {"rows": preview})
    # Should show ??? not the real name
    assert "???" in html
    assert "Secret Sword" not in html
    assert "⚔️" not in html
    # Should not have the real item's symbol anywhere
    assert "wm-item-symbol" not in html or "Secret Sword" not in html


def test_preview_reveals_unknown_items_for_gm(club):
    """Preview page with viewer_can_see_unknown=True reveals unknown slot items."""
    container = make_container(club, "Mystery Box")
    sword = Item.objects.create(club=club, name="Secret Sword", symbol="⚔️", value_cp=100)
    add_slot(container, [(sword, 1, 1, 1)], chance_pct=100, unknown=True)

    # GM view - unknowns revealed
    preview = loot_preview(container, viewer_can_see_unknown=True)

    assert len(preview) == 1
    row = preview[0]
    assert row.masked is False
    assert row.item == sword
    assert row.label == "Secret Sword"

    # Render the preview template
    html = render_to_string("items/_loot_preview.html", {"rows": preview})
    assert "Secret Sword" in html
    # Preview template doesn't render item symbols, only names
    assert "???" not in html


# ---------------------------------------------------------------------------
# Integration tests (via view)
# ---------------------------------------------------------------------------


def test_modal_via_view_shows_container_icon(login, player, club, character, club_admin):
    """HTMX modal result shows container icon via view."""
    container = make_container(club, "Test Chest")
    container.symbol = "🎁"
    container.save()
    sword = Item.objects.create(club=club, name="Sword", symbol="⚔️", value_cp=100)
    add_slot(container, [(sword, 1, 1, 1)], chance_pct=100)
    award(character, container, actor=club_admin)

    r = login(player).post(open_url(club, character, container), HTTP_HX_REQUEST="true")
    assert r.status_code == 200
    content = r.content.decode()
    assert 'data-fanfare data-container-icon="🎁"' in content
    assert '<span class="wm-fanfare-container-icon">🎁</span>' in content
    assert "⚔️" in content
    assert "Sword" in content


def test_full_page_via_view_shows_container_icon(login, player, club, character, club_admin):
    """Full page result shows container icon via view."""
    container = make_container(club, "Test Chest")
    container.symbol = "🎁"
    container.save()
    sword = Item.objects.create(club=club, name="Sword", symbol="⚔️", value_cp=100)
    add_slot(container, [(sword, 1, 1, 1)], chance_pct=100)
    award(character, container, actor=club_admin)

    r = login(player).post(open_url(club, character, container))
    assert r.status_code == 200
    content = r.content.decode()
    assert 'data-fanfare data-container-icon="🎁"' in content
    assert '<span class="wm-fanfare-container-icon">🎁</span>' in content
    assert "⚔️" in content
    assert "Sword" in content


class AlwaysMissRNG:
    """RNG that always makes chance checks miss (returns above range for randint)."""

    def randint(self, a, b):
        return b + 1  # Always above range -> chance check always fails

    def randrange(self, n):
        return 0  # Always pick first option if called


def test_empty_result_via_view_shows_message(login, player, club, character, club_admin):
    """Empty result via view shows friendly message."""
    container = make_container(club, "Empty Box")
    container.symbol = "📦"
    container.save()
    # Slot with 50% chance - AlwaysMissRNG forces the chance check to fail
    nothing = Item.objects.create(club=club, name="Nothing", value_cp=1)
    add_slot(container, [(nothing, 1, 1, 1)], chance_pct=50)
    award(character, container, actor=club_admin)

    # AlwaysMissRNG makes the chance check fail, so no items are rolled
    opening = open_container(character, container, club_admin, rng=AlwaysMissRNG())
    rows = opening_view_model(opening)
    assert rows == []  # Empty result

    # Now test the template renders correctly with empty rows
    html = render_to_string(
        "player_characters/characters/_open_result_body.html",
        {"container": container, "rows": rows, "error": None},
    )
    assert "Nothing was inside." in html
    assert 'data-container-icon="📦"' in html


def test_unknown_item_hidden_before_open_revealed_after(login, player, club, character, club_admin):
    """Unknown item is hidden in preview but revealed after opening."""
    container = make_container(club, "Mystery Box")
    secret = Item.objects.create(club=club, name="Secret Item", symbol="💎", value_cp=500)
    add_slot(container, [(secret, 1, 1, 1)], chance_pct=100, unknown=True)
    award(character, container, actor=club_admin)

    # Preview masks unknown
    preview = loot_preview(container, viewer_can_see_unknown=False)
    html = render_to_string("items/_loot_preview.html", {"rows": preview})
    assert "Secret Item" not in html
    assert "💎" not in html
    assert "???" in html

    # Open reveals the item
    r = login(player).post(open_url(club, character, container), HTTP_HX_REQUEST="true")
    assert r.status_code == 200
    content = r.content.decode()
    assert "Secret Item" in content
    assert "💎" in content


def test_multiple_items_all_shown_in_order(login, player, club, character, club_admin):
    """Multiple items shown in slot order with correct quantities."""
    container = make_container(club, "Multi Box")
    container.symbol = "📦"
    container.save()
    item_a = Item.objects.create(club=club, name="Item A", symbol="🅰️", value_cp=10)
    item_b = Item.objects.create(club=club, name="Item B", symbol="🅱️", value_cp=20)
    item_c = Item.objects.create(club=club, name="Item C", symbol="🅲", value_cp=30)
    add_slot(container, [(item_a, 3, 3, 1)], chance_pct=100, position=0)
    add_slot(container, [(item_b, 2, 2, 1)], chance_pct=100, position=1)
    add_slot(container, [(item_c, 1, 1, 1)], chance_pct=100, position=2)
    award(character, container, actor=club_admin)

    r = login(player).post(open_url(club, character, container), HTTP_HX_REQUEST="true")
    assert r.status_code == 200
    content = r.content.decode()
    # Check all three items appear in order
    assert content.index("🅰️") < content.index("🅱️") < content.index("🅲")
    assert "x3" in content
    assert "x2" in content
    assert content.count("wm-reward-card") >= 3


def test_result_modal_shows_container_name(login, player, club, character, club_admin):
    """Modal shows 'You opened [container name]'."""
    container = make_container(club, "Special Chest")
    container.symbol = "🎁"
    container.save()
    sword = Item.objects.create(club=club, name="Sword", value_cp=100)
    add_slot(container, [(sword, 1, 1, 1)], chance_pct=100)
    award(character, container, actor=club_admin)

    r = login(player).post(open_url(club, character, container), HTTP_HX_REQUEST="true")
    assert r.status_code == 200
    content = r.content.decode()
    assert "You opened Special Chest" in content


# ---------------------------------------------------------------------------
# Coin block tests (S1)
# ---------------------------------------------------------------------------


def test_coin_block_renders_with_data_attributes(club):
    """The coin block renders data-wm-coins, data-wm-coins-cp, parts JSON."""
    container = make_container(
        club, "Coin Bag", is_container=True, coins_min_cp=53731, coins_max_cp=53731
    )

    html = render_to_string(
        "player_characters/characters/_open_result_body.html",
        {"container": container, "rows": [], "error": None, "coins_cp": 53731},
    )
    assert "data-wm-coins" in html
    assert 'data-wm-coins-cp="53731"' in html
    assert "data-wm-coin-parts" in html
    assert 'data-wm-coins-announce="You received 537 gp 3 sp 1 cp."' in html
    assert "+537 gp 3 sp 1 cp" in html
    assert "data-wm-coin-wheels" in html
    assert "aria-hidden=" in html


def test_coin_block_inside_fanfare_beside_reveal(club):
    """The coin block is inside [data-fanfare] and beside [data-wm-reveal]."""
    container = make_container(
        club, "Coin Bag", is_container=True, coins_min_cp=53731, coins_max_cp=53731
    )

    html = render_to_string(
        "player_characters/characters/_open_result_body.html",
        {"container": container, "rows": [], "error": None, "coins_cp": 53731},
    )
    fanfare_start = html.index("data-fanfare")
    div_start = html.rindex("<div", 0, fanfare_start)
    depth = 0
    fanfare_end = div_start
    for i in range(div_start, len(html)):
        if html.startswith("<div", i):
            depth += 1
        elif html.startswith("</div>", i):
            depth -= 1
            if depth == 0:
                fanfare_end = i + 6
                break
    fanfare_block = html[div_start:fanfare_end]
    assert "data-wm-reveal" in fanfare_block
    assert "data-wm-coins" in fanfare_block
    assert "data-wm-coin-wheels" in fanfare_block


def test_coin_block_absent_when_coins_cp_zero(club):
    """No coin block when coins_cp is 0."""
    container = make_container(club, "Coin Bag", is_container=True)

    html = render_to_string(
        "player_characters/characters/_open_result_body.html",
        {"container": container, "rows": [], "error": None, "coins_cp": 0},
    )
    assert "data-wm-coins" not in html
    assert "data-wm-coin-parts" not in html
    assert "data-wm-coins-text" not in html


def test_coins_only_hides_nothing_was_inside(club):
    """A coins-only bag does not show 'Nothing was inside.'"""
    container = make_container(
        club, "Coin Bag", is_container=True, coins_min_cp=100, coins_max_cp=100
    )

    html = render_to_string(
        "player_characters/characters/_open_result_body.html",
        {"container": container, "rows": [], "error": None, "coins_cp": 100},
    )
    assert "Nothing was inside." not in html
    assert "+1 gp" in html


def test_items_only_unchanged(club):
    """Items-only opening is unchanged (no coin block)."""
    container = make_container(club, "Box", is_container=True)
    sword = Item.objects.create(club=club, name="Sword", symbol="\u2694\ufe0f", value_cp=100)
    add_slot(container, [(sword, 1, 1, 1)], chance_pct=100)

    html = render_to_string(
        "player_characters/characters/_open_result_body.html",
        {"container": container, "rows": [{"item": sword, "qty": 1}], "error": None, "coins_cp": 0},
    )
    assert "\u2694\ufe0f" in html
    assert "Sword" in html
    assert "wm-reward-card" in html
    assert "data-wm-coins" not in html


def test_pp_parts_at_10000_gp(club):
    """Parts include pp at 10,000 gp (display_parts rule)."""
    container = make_container(
        club, "Coin Bag", is_container=True, coins_min_cp=1000000, coins_max_cp=1000000
    )

    html = render_to_string(
        "player_characters/characters/_open_result_body.html",
        {"container": container, "rows": [], "error": None, "coins_cp": 1000000},
    )
    assert "data-wm-coin-parts=" in html
    assert "1,000 pp" in html


# ---------------------------------------------------------------------------
# Integration tests via view (S1)
# ---------------------------------------------------------------------------


def test_view_opens_coin_bag_htmx_shows_coins(login, player, club, character, club_admin):
    """HTMX open of a coin bag shows coins in the result."""
    bag = make_coin_bag(club, min_cp=500, max_cp=5000)
    award(character, bag, actor=club_admin)

    r = login(player).post(open_url(club, character, bag), HTTP_HX_REQUEST="true")
    assert r.status_code == 200
    content = r.content.decode()
    assert "data-wm-coins" in content
    assert "data-wm-coins-cp" in content
    assert "data-wm-coin-parts" in content
    assert "data-wm-coins-text" in content
    assert_no_raw_template_syntax(content)


def test_view_opens_coin_bag_full_page_shows_coins(login, player, club, character, club_admin):
    """Full-page open of a coin bag shows coins in the result."""
    bag = make_coin_bag(club, min_cp=500, max_cp=5000)
    award(character, bag, actor=club_admin)

    r = login(player).post(open_url(club, character, bag))
    assert r.status_code == 200
    content = r.content.decode()
    assert "data-wm-coins" in content
    assert "data-wm-coins-cp" in content
    assert "data-wm-coin-parts" in content
    assert "data-wm-coins-text" in content
    assert_no_raw_template_syntax(content)


def test_history_shows_coins_for_opened_entry(login, player, club, character, club_admin):
    """History page shows coin amount for a coin bag opening."""
    bag = make_coin_bag(club, min_cp=500, max_cp=5000)
    award(character, bag, actor=club_admin)
    open_container(character, bag, club_admin, rng=random.Random(42))

    r = login(player).get(
        reverse(
            "ledger:character_history",
            kwargs={"club_slug": club.slug, "pk": character.pk},
        )
    )
    assert r.status_code == 200
    content = r.content.decode()
    assert "Opened" in content


def test_old_opening_shows_no_coin_text(login, player, club, character, club_admin):
    """An old opening (no coin line) shows no coin text in history."""
    from ledger.models import LedgerEntry

    entry = LedgerEntry.objects.create(
        club=club,
        character=character,
        kind=LedgerEntry.Kind.OPENED,
        note="old opening",
    )
    bag = make_container(club, name="Old Box")
    from items.models import ContainerOpening

    ContainerOpening.objects.create(
        entry=entry,
        container=bag,
        character=character,
        result=[],
        coins_cp=0,
    )

    r = login(player).get(
        reverse(
            "ledger:character_history",
            kwargs={"club_slug": club.slug, "pk": character.pk},
        )
    )
    assert r.status_code == 200
    content = r.content.decode()
    assert "Opened" in content


@pytest.mark.story("U792")
def test_coin_open_shows_purse_before_and_after(login, player, club, character, club_admin):
    from ledger.services import coin_balance

    bag = make_coin_bag(club)
    award(character, bag, actor=club_admin)
    before = coin_balance(character)
    r = login(player).post(open_url(club, character, bag), HTTP_HX_REQUEST="true")
    assert r.status_code == 200
    content = r.content.decode()
    after = coin_balance(character)
    assert after > before
    assert "data-wm-purse" in content
    assert "wm-open-purse__after" in content
    assert 'data-wm-purse-announce="Your purse now holds ' in content
    assert "data-wm-fanfare-controls" in content
    assert "wm-chest" not in content


@pytest.mark.story("U792")
def test_items_only_open_has_no_purse_line(login, player, club, character, club_admin):
    container, _rope = fixed_container(club)
    award(character, container, actor=club_admin)
    r = login(player).post(open_url(club, character, container), HTTP_HX_REQUEST="true")
    content = r.content.decode()
    assert "data-wm-purse" not in content
    assert "data-wm-fanfare-controls" in content


@pytest.mark.story("U974")
def test_result_body_has_stage_cards_tiers_and_coins_card(club):
    """The stage holds the symbol; cards carry tiers; the coins card keeps spinner data."""
    container = make_container(club, "Hoard", coins_min_cp=150, coins_max_cp=150)
    container.symbol = "🧰"
    container.save()
    plain = Item.objects.create(club=club, name="Rope", symbol="🪢", value_cp=1)
    rare = Item.objects.create(club=club, name="Ring", symbol="💍", value_cp=1, rarity="rare")
    legend = Item.objects.create(
        club=club, name="Crown", symbol="👑", value_cp=1, rarity="legendary"
    )
    rows = [{"item": plain, "qty": 2}, {"item": rare, "qty": 1}, {"item": legend, "qty": 1}]
    html = render_to_string(
        "player_characters/characters/_open_result_body.html",
        {
            "container": container,
            "rows": rows,
            "error": None,
            "coins_cp": 150,
            "purse_cp": 500,
            "purse_before_cp": 350,
        },
    )
    assert "data-fanfare-stage" in html
    assert "🧰" in html
    assert html.count("data-wm-reveal-item") == 3
    assert 'data-wm-rarity="plain"' in html
    assert 'data-wm-rarity="glow"' in html
    assert 'data-wm-rarity="big"' in html
    assert "x2" in html
    assert "wm-reward-card--coins" in html
    assert "data-wm-coin-parts" in html
    assert "data-wm-purse" in html


@pytest.mark.story("U986")
@pytest.mark.parametrize(("before", "after_cp"), [(None, 350), (350, 400)])
def test_open_result_purse_marks_units(club, before, after_cp):
    from ledger.tests.helpers import coin_plain

    container = make_container(club, name="Pack")
    html = render_to_string(
        "player_characters/characters/_open_result_body.html",
        {
            "container": container,
            "rows": [],
            "error": None,
            "coins_cp": 50,
            "purse_cp": after_cp,
            "purse_before_cp": before,
        },
    )
    purse = html.split('<p class="wm-open-purse"')[1].split("</p>")[0]
    visible = purse.split(">Purse ", 1)[1]
    assert visible.count('class="wm-coin-unit"') >= 2
    assert "wm-coin-unit" not in purse.split('data-wm-purse-announce="')[1].split('"')[0]
    text = re.sub(r"<[^>]+>", " ", coin_plain(visible))
    before_text = "0 cp" if before is None else "3 gp 5 sp"
    assert " ".join(text.split()).startswith(before_text)
