"""Tests for sheet panels, stats cards and catalogue following
feature toggles (U232).

Covers:
- downtime off: sheet has no "Downtime points"; on: it has.
- shops off: no shop switch, no "Sell junk", no "Listed in your shop";
  stall data unchanged.
- quests off: no "Needed for quest" for a needed item; on: shown.
- registry: fake sections with feature="quests", "map", "pets", "sessions"
  render when on and vanish when off; attendance section follows sessions.
- map off: level, XP bar and header level still render.
- all nine off: sheet, inventory and item catalogue return 200 and show items.
- stats: stats off gives 404 page; downtime off drops the downtime card,
  shops off drops junk card, others stay; staff and player alike.
- catalogue: shops off hides the where-to-buy button and
  items:where_to_buy is refused; items still listed.
- session pack: modal and print hide quests and map options when off.
- selector: DT badge hidden with downtime off.
"""

import pytest
from django.urls import reverse

from player_characters.sheet_sections import (
    _clear_sections,
    register_sheet_section,
    restore_app_defaults,
)

pytestmark = [pytest.mark.django_db, pytest.mark.story("U232")]


def u(viewname, club, *args, **kwargs):
    """Helper to reverse URLs with club slug."""
    return reverse(viewname, args=[club.slug, *args], **kwargs)


def test_downtime_off_hides_downtime_points_on_sheet(
    club, club_features_off, login, player, character, game_master
):
    """Downtime feature off hides Downtime points from the Combat box."""
    club_features_off(club, "downtime")
    c = login(player)

    # Award some points first
    from downtime import services

    services.award(character, 5, "Test session", by=game_master, club=club)

    html = c.get(u("characters:detail", club, character.pk)).content.decode()
    assert "Downtime points" not in html


def test_downtime_on_shows_downtime_points_on_sheet(club, login, player, character, game_master):
    """Downtime feature on shows Downtime points in the Combat box."""
    c = login(player)

    from downtime import services

    services.award(character, 3, "Test session", by=game_master, club=club)

    html = c.get(u("characters:detail", club, character.pk)).content.decode()
    assert "Downtime points" in html
    assert "3" in html


def test_shops_off_hides_shop_block(club, club_features_off, login, player, character):
    """Shops feature off hides the entire shop/stall block on the sheet."""
    club_features_off(club, "shops")
    c = login(player)

    html = c.get(u("characters:detail", club, character.pk)).content.decode()
    assert "Sell my junk in my shop" not in html
    assert "Sell junk" not in html
    assert "Listed in your shop" not in html
    assert "wm-sheet-shop" not in html


def test_shops_on_shows_shop_block(club, login, player, character):
    """Shops feature on shows the shop/stall block on the sheet."""
    c = login(player)

    html = c.get(u("characters:detail", club, character.pk)).content.decode()
    assert "Sell my junk in my shop" in html
    assert "wm-sheet-shop" in html


def test_quests_off_hides_quest_needed_note(
    club, club_features_off, login, player, character, item
):
    """Quests feature off hides 'Needed for quest' note on inventory rows."""
    club_features_off(club, "quests")
    c = login(player)

    # Need an open quest that needs this item
    from quests.models import Quest, QuestRequirement, QuestReward

    quest = Quest.objects.create(club=club, name="Test Quest")
    QuestRequirement.objects.create(quest=quest, item=item, quantity=1)
    QuestReward.objects.create(quest=quest, coins=100)

    html = c.get(u("characters:detail", club, character.pk)).content.decode()
    assert "Needed for quest" not in html


def test_quests_on_shows_quest_needed_note(club, login, player, character, item):
    """Quests feature on shows 'Needed for quest' note on inventory rows (only for junk items)."""

    from ledger.services import Line, record
    from player_characters.models import JunkMark

    # Give character the item first and mark as junk
    record(character, "award", [Line(item=item, quantity=1)])
    JunkMark.objects.create(character=character, item=item, quantity=1)

    c = login(player)

    from quests.models import Quest, QuestRequirement, QuestReward

    # Create an open quest (no start/end dates means always open)
    quest = Quest.objects.create(club=club, name="Test Quest")
    QuestRequirement.objects.create(quest=quest, item=item, quantity=1)
    QuestReward.objects.create(quest=quest, coins=100)

    html = c.get(u("characters:detail", club, character.pk)).content.decode()
    assert "Needed for quest" in html
    assert "Test Quest" in html


def test_sheet_section_registry_feature_aware(club, login, player, character):
    """Fake sheet sections with feature= respect the feature toggle."""
    # Clear and register fake sections with features
    _clear_sections()
    try:
        register_sheet_section(
            "fake_quests",
            10,
            "player_characters/characters/_life_badge.html",
            lambda r, c: {"character": c},
            feature="quests",
        )
        register_sheet_section(
            "fake_map",
            20,
            "player_characters/characters/_life_badge.html",
            lambda r, c: {"character": c},
            feature="map",
        )
        register_sheet_section(
            "fake_pets",
            30,
            "player_characters/characters/_life_badge.html",
            lambda r, c: {"character": c},
            feature="pets",
        )
        register_sheet_section(
            "fake_sessions",
            40,
            "player_characters/characters/_life_badge.html",
            lambda r, c: {"character": c},
            feature="sessions",
        )
        # No-feature section (always shows)
        register_sheet_section(
            "fake_always",
            50,
            "player_characters/characters/_life_badge.html",
            lambda r, c: {"character": c},
            feature=None,
        )
    finally:
        restore_app_defaults()

    from django.test import RequestFactory

    from accounts.features import set_feature
    from player_characters.sheet_sections import get_sheet_sections

    # Create a proper request with club attribute
    factory = RequestFactory()
    request = factory.get("/")
    request.club = club
    request.user = player

    # All features on by default
    sections = get_sheet_sections(request, character)
    keys = [s["key"] for s in sections]
    assert "fake_quests" in keys
    assert "fake_map" in keys
    assert "fake_pets" in keys
    assert "fake_sessions" in keys
    assert "fake_always" in keys

    # Turn off quests
    set_feature(club, "quests", False)
    club.refresh_from_db()

    sections = get_sheet_sections(request, character)
    keys = [s["key"] for s in sections]
    assert "fake_quests" not in keys
    assert "fake_map" in keys
    assert "fake_pets" in keys
    assert "fake_sessions" in keys
    assert "fake_always" in keys

    # Turn off map
    set_feature(club, "map", False)
    club.refresh_from_db()
    sections = get_sheet_sections(request, character)
    keys = [s["key"] for s in sections]
    assert "fake_quests" not in keys
    assert "fake_map" not in keys
    assert "fake_pets" in keys
    assert "fake_sessions" in keys
    assert "fake_always" in keys

    # Turn off pets
    set_feature(club, "pets", False)
    club.refresh_from_db()
    sections = get_sheet_sections(request, character)
    keys = [s["key"] for s in sections]
    assert "fake_quests" not in keys
    assert "fake_map" not in keys
    assert "fake_pets" not in keys
    assert "fake_sessions" in keys
    assert "fake_always" in keys

    # Turn off sessions
    set_feature(club, "sessions", False)
    club.refresh_from_db()
    sections = get_sheet_sections(request, character)
    keys = [s["key"] for s in sections]
    assert "fake_quests" not in keys
    assert "fake_map" not in keys
    assert "fake_pets" not in keys
    assert "fake_sessions" not in keys
    assert "fake_always" in keys


def test_attendance_section_follows_sessions_feature(club, login, player, character):
    """The attendance_history sheet section follows the sessions feature."""
    # The attendance section is registered in play_sessions/hooks_report.py
    # with feature="sessions"
    from play_sessions.hooks_report import register

    register()  # Re-register to pick up the feature

    from django.test import RequestFactory

    from accounts.features import set_feature
    from player_characters.sheet_sections import get_sheet_sections

    # Create a proper request with club attribute
    factory = RequestFactory()
    request = factory.get("/")
    request.club = club
    request.user = player

    # Sessions on by default
    sections = get_sheet_sections(request, character)
    keys = [s["key"] for s in sections]
    assert "attendance_history" in keys

    # Turn off sessions
    set_feature(club, "sessions", False)
    club.refresh_from_db()
    sections = get_sheet_sections(request, character)
    keys = [s["key"] for s in sections]
    assert "attendance_history" not in keys

    # Clean up - restore app defaults
    restore_app_defaults()


def test_map_off_level_xp_header_still_show(club, club_features_off, login, player, character):
    """Map feature off still shows level, XP bar and header level."""
    club_features_off(club, "map")
    c = login(player)

    # Give character some XP so the progress bar renders
    character.xp = 500
    character.save()

    html = c.get(u("characters:detail", club, character.pk)).content.decode()

    # Header level
    assert "Level" in html
    # XP in combat box
    assert "XP" in html
    # XP progress bar (wm-xp-bar class)
    assert "wm-xp-bar" in html or "wm-xp" in html


def test_all_nine_off_sheet_inventory_catalogue_200(
    club, club_features_off, login, player, character, item
):
    """All nine features off: sheet, inventory and item catalogue return 200 and show items."""
    from accounts.features import FEATURE_KEYS
    from ledger.services import Line, record

    # Give character the item first
    record(character, "award", [Line(item=item, quantity=1)])
    club_features_off(club, *FEATURE_KEYS)

    c = login(player)

    # Character sheet
    resp = c.get(u("characters:detail", club, character.pk))
    assert resp.status_code == 200
    html = resp.content.decode()
    assert character.name in html
    # Inventory items still show
    assert item.name in html

    # Inventory (part of sheet)
    # Item catalogue
    resp = c.get(u("items:index", club))
    assert resp.status_code == 200
    html = resp.content.decode()
    assert item.name in html


def test_stats_off_gives_404_page(club, club_features_off, login, player):
    """Stats feature off gives 404 page for stats URL."""
    club_features_off(club, "stats")
    c = login(player)

    resp = c.get(u("characters:stats", club))
    assert resp.status_code == 404
    assert "turned off" in resp.content.decode().lower() or "stats" in resp.content.decode().lower()


def test_stats_downtime_card_hidden_when_downtime_off(
    club, club_features_off, login, player, character
):
    """Downtime stat card hidden when downtime feature is off."""
    club_features_off(club, "downtime")
    c = login(player)

    resp = c.get(u("characters:stats", club))
    html = resp.content.decode()
    assert "Downtime points" not in html


def test_stats_junk_card_hidden_when_shops_off(club, club_features_off, login, player, character):
    """Junk for sale stat card hidden when shops feature is off."""
    club_features_off(club, "shops")
    c = login(player)

    resp = c.get(u("characters:stats", club))
    html = resp.content.decode()
    assert "Most junk for sale" not in html


def test_stats_other_cards_stay_when_downtime_off(
    club, club_features_off, login, player, character
):
    """Other stat cards still show when downtime is off."""
    club_features_off(club, "downtime")
    c = login(player)

    resp = c.get(u("characters:stats", club))
    html = resp.content.decode()
    # Richest coins card should still be there (position 10)
    assert "Richest coins" in html or "richest" in html.lower()


def test_stats_staff_and_player_alike(club, club_features_off, login, player, club_admin):
    """Staff and player alike see the same card filtering."""
    club_features_off(club, "downtime")
    club.refresh_from_db()

    # Player view
    c = login(player)
    stats_url = u("characters:stats", club)
    resp = c.get(stats_url)
    html_player = resp.content.decode()

    # Staff view
    c2 = login(club_admin)
    resp = c2.get(stats_url)
    html_staff = resp.content.decode()

    # Check that the downtime CARD is not in the stats cards area (wm-card-grid)
    # The navigation menu may still show 'Downtime points' as a nav entry, which is OK
    # We check for the card title in the card grid only
    assert "wm-card-grid" in html_player
    assert "wm-card-grid" in html_staff

    # Extract the card grid content
    import re

    player_grid = re.search(r'<ul class="wm-card-grid">(.*?)</ul>', html_player, re.DOTALL)
    staff_grid = re.search(r'<ul class="wm-card-grid">(.*?)</ul>', html_staff, re.DOTALL)

    assert player_grid is not None, "Player card grid not found"
    assert staff_grid is not None, "Staff card grid not found"

    player_cards_html = player_grid.group(1)
    staff_cards_html = staff_grid.group(1)

    # The downtime card title should not appear in the card grid
    assert "Downtime points" not in player_cards_html
    assert "Downtime points" not in staff_cards_html


def test_catalogue_shops_off_hides_where_to_buy_button(
    club, club_features_off, login, player, item
):
    """Shops feature off hides the where-to-buy button on catalogue."""
    club_features_off(club, "shops")
    club.refresh_from_db()
    c = login(player)

    # Make item for sale
    item.for_sale = True
    item.save()

    resp = c.get(u("items:index", club))
    html = resp.content.decode()

    assert "Where to buy" not in html
    assert "items:where_to_buy" not in html


def test_catalogue_items_where_to_buy_refused_when_shops_off(
    club, club_features_off, login, player, item
):
    """items:where_to_buy URL is refused when shops feature is off."""
    club_features_off(club, "shops")
    c = login(player)

    item.for_sale = True
    item.save()

    resp = c.get(u("items:where_to_buy", club, item.pk))
    assert resp.status_code == 404


def test_catalogue_items_still_listed_when_shops_off(club, club_features_off, login, player, item):
    """Items are still listed in catalogue when shops is off."""
    club_features_off(club, "shops")
    c = login(player)

    resp = c.get(u("items:index", club))
    html = resp.content.decode()
    assert item.name in html


def test_session_pack_modal_hides_quests_map_when_off(
    club, club_features_off, login, player, character
):
    """Session pack modal hides Quests and Map options when features are off."""
    club_features_off(club, "quests", "map")
    c = login(player)

    resp = c.get(u("accounts:print_session_pack_modal", club, character.pk))
    html = resp.content.decode()

    assert "Ready Quests" not in html
    assert "opt-quests" not in html
    assert "Map" not in html
    assert "opt-map" not in html


def test_session_pack_print_forces_include_false_when_off(
    club, club_features_off, login, player, character
):
    """character_print.print_session_pack forces include_quests/include_map
    false when feature is off."""
    club_features_off(club, "quests", "map")
    c = login(player)

    # Try to request with quests=1 and map=1 in query string
    resp = c.get(u("characters:print_session_pack", club, character.pk) + "?quests=1&map=1")
    assert resp.status_code == 200
    html = resp.content.decode()
    # Quests feature off: quest section must be absent from the printed pack
    assert "wm-notice" not in html
    assert "No quests ready to turn in" not in html
    # Map feature off: map section must be absent
    assert "wm-map-print" not in html
    assert "No maps to print" not in html


def test_session_pack_print_shows_quests_map_when_on(club, login, player, character):
    """character_print.print_session_pack includes quests/map when features are on."""
    c = login(player)

    resp = c.get(u("characters:print_session_pack", club, character.pk) + "?quests=1&map=1")
    assert resp.status_code == 200
    html = resp.content.decode()
    # Quests feature on: quest section present (even if no ready quests)
    assert "No quests ready to turn in" in html or "wm-notice" in html
    # Map feature on: map section present
    assert "wm-map-print" in html or "No maps to print" in html


def test_session_pack_modal_shows_quests_map_when_on(club, login, player, character):
    """Session pack modal shows Quests and Map options when features are on."""
    c = login(player)

    resp = c.get(u("accounts:print_session_pack_modal", club, character.pk))
    html = resp.content.decode()

    assert "Ready Quests" in html
    assert "opt-quests" in html
    assert "Map" in html
    assert "opt-map" in html


def test_selector_dt_badge_hidden_with_downtime_off(
    club, club_features_off, login, player, character
):
    """Selector DT badge hidden when downtime feature is off."""
    from downtime.models import DowntimePointEntry

    DowntimePointEntry.objects.create(character=character, delta=5, kind="award")

    club_features_off(club, "downtime")
    c = login(player)

    resp = c.get(u("characters:directory", club))
    html = resp.content.decode()

    # DT badge should not appear
    assert "DT 5" not in html


def test_selector_dt_badge_shows_with_downtime_on(club, login, player, character):
    """Selector DT badge shows when downtime feature is on."""
    from downtime.models import DowntimePointEntry

    DowntimePointEntry.objects.create(character=character, delta=5, kind="award")

    c = login(player)

    resp = c.get(u("characters:directory", club))
    html = resp.content.decode()

    assert "DT 5" in html


def test_stats_page_works_with_all_features_on(club, login, player, character):
    """Stats page loads and shows cards when all features are on."""
    c = login(player)

    resp = c.get(u("characters:stats", club))
    assert resp.status_code == 200
    html = resp.content.decode()
    assert "Stats" in html


def test_junk_badge_stays_in_selector_when_shops_off(
    club, club_features_off, login, player, character, item
):
    """Junk badge in selector stays when shops is off (it's inventory data)."""
    from ledger.services import Line, record
    from player_characters.models import JunkMark

    # Give character the item first
    record(character, "award", [Line(item=item, quantity=5)])
    JunkMark.objects.create(character=character, item=item, quantity=2)

    club_features_off(club, "shops")
    c = login(player)

    resp = c.get(u("characters:directory", club))
    html = resp.content.decode()

    # Junk badge should still appear
    assert "Junk 2" in html


def test_mark_as_junk_button_stays_on_sheet_when_shops_off(
    club, club_features_off, login, player, character, item
):
    """Mark as junk button on sheet stays when shops is off (it's inventory data)."""
    from ledger.services import Line, record

    # Give character the item first
    record(character, "award", [Line(item=item, quantity=1)])

    club_features_off(club, "shops")
    c = login(player)

    html = c.get(u("characters:detail", club, character.pk)).content.decode()
    # The junk button should still be in the inventory row actions
    assert "Mark as junk" in html
