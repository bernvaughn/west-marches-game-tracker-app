"""Tests for the Ready-for-the-next-session dashboard card (story U173)."""

from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from accounts.dashboard_providers import get_provider
from accounts.models import Club, Membership, User
from downtime import services as downtime_services
from downtime.models import DowntimeAction, DowntimeEntry, DowntimePointEntry
from items.models import Item
from ledger.services import Line, record
from play_sessions.models import PlayerRSVP, PlaySession
from player_characters.junk import set_junk
from player_characters.models import Character
from player_characters.player_shop import listed_quantity
from quests.models import Quest, QuestCompletion, QuestRequirement, QuestReward
from quests.services import turn_in as quest_turn_in
from starting_equipment.models import (
    MagicEntitlement,
    MagicStartingSlot,
    StartingEquipmentLevelCoins,
    StartingEquipmentTemplate,
)
from tests.html_utils import strip_tokens


def _membership(player, club):
    return Membership.objects.get(user=player, club=club)


def _provider_request(club, player):
    request = SimpleNamespace()
    request.club = club
    request.user = player
    return request


def _upcoming_session(club, title="The Whispering Caves", days=2, cancelled=False):
    now = timezone.now()
    return PlaySession.objects.create(
        club=club,
        title=title,
        starts_at=now + timedelta(days=days),
        ends_at=now + timedelta(days=days, hours=4),
        cancelled=cancelled,
    )


def _ended_session(club, title="The Sunless Cellar", days=2):
    now = timezone.now()
    return PlaySession.objects.create(
        club=club,
        title=title,
        starts_at=now - timedelta(days=days),
        ends_at=now - timedelta(days=days) + timedelta(hours=4),
        cancelled=False,
    )


def _dashboard_get(login, player, club):
    c = login(player)
    return c.get(reverse("accounts:player_dashboard", args=[club.slug]))


def _ready_result(club, player, character):
    provider = get_provider("ready")
    return provider.get_context(
        _provider_request(club, player), club, character, _membership(player, club)
    )


# Override the shared blank `character` fixture with a complete one so existing
# tests do not suddenly gain info rows.
@pytest.fixture
def character(club, player):
    owner = Membership.objects.get(user=player, club=club)
    return Character.objects.create(
        club=club,
        owner=owner,
        name="Aria",
        char_class="Fighter",
        species="Human",
        background="Soldier",
        level=1,
        max_hp=10,
        armor_class=12,
        strength=10,
        dexterity=14,
        constitution=12,
        intelligence=13,
        wisdom=15,
        charisma=11,
        description="Bold",
    )


# ---------------------------------------------------------------------------
# Fixtures for downtime
# ---------------------------------------------------------------------------


@pytest.fixture
def downtime_action(club):
    return DowntimeAction.objects.create(
        club=club,
        name="Work at a bakery",
        cost=1,
        start_date=timezone.localdate() - timedelta(days=1),
    )


@pytest.fixture
def downtime_entries(downtime_action):
    return [
        DowntimeEntry.objects.create(
            action=downtime_action, label="Bread", weight=3, coins=10, order=0
        ),
        DowntimeEntry.objects.create(action=downtime_action, label="Nothing", weight=1, order=1),
    ]


# ---------------------------------------------------------------------------
# Provider attributes and grid position
# ---------------------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_provider_attributes(club, player, character, login):
    provider = get_provider("ready")
    quick_actions = get_provider("quick_actions")

    assert provider.key == "ready"
    assert provider.order < quick_actions.order
    assert provider.template == "accounts/_dashboard_ready.html"

    _upcoming_session(club)
    content = _dashboard_get(login, player, club).content.decode()
    assert 'id="dashboard-card-ready"' in content
    assert 'id="dashboard-card-quests"' in content
    assert content.index('id="dashboard-card-ready"') < content.index('id="dashboard-card-quests"')


# ---------------------------------------------------------------------------
# Hide rule
# ---------------------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_hidden_when_no_session_and_no_rows(club, player, character, login):
    content = _dashboard_get(login, player, club).content.decode()
    assert 'id="dashboard-card-ready"' not in content

    provider = get_provider("ready")
    assert not provider.should_show(
        _provider_request(club, player), club, character, _membership(player, club)
    )

    c = login(player)
    resp = c.get(reverse("accounts:dashboard_partial", args=[club.slug, "ready"]))
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# RSVP row
# ---------------------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_rsvp_row_pending_then_done(club, player, character, login):
    session = _upcoming_session(club)
    membership = _membership(player, club)
    detail_url = reverse("play_sessions:session_detail", args=[club.slug, session.pk])

    c = login(player)
    content = strip_tokens(
        c.get(reverse("accounts:player_dashboard", args=[club.slug])).content.decode()
    )
    assert "Answer the RSVP for The Whispering Caves" in content
    assert f'href="{detail_url}"' in content
    assert "To do" in content
    assert "Done" not in content

    PlayerRSVP.objects.create(session=session, member=membership, answer="yes")
    content = strip_tokens(
        c.get(reverse("accounts:player_dashboard", args=[club.slug])).content.decode()
    )
    assert "You said Yes" in content
    assert "Done" in content


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_rsvp_row_skipped_for_cancelled_and_started(club, player, character, login):
    _upcoming_session(club, title="Cancelled Cave", days=2, cancelled=True)
    PlaySession.objects.create(
        club=club,
        title="Started Cave",
        starts_at=timezone.now() - timedelta(hours=1),
        ends_at=timezone.now() + timedelta(hours=3),
        cancelled=False,
    )
    content = _dashboard_get(login, player, club).content.decode()
    assert "Answer the RSVP for Cancelled Cave" not in content
    assert "Answer the RSVP for Started Cave" not in content
    assert 'id="dashboard-card-ready"' in content


# ---------------------------------------------------------------------------
# Quests row: pending -> done after real turn-in
# ---------------------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_quests_row_pending_then_done(club, player, character, item, give, quest):
    _ended_session(club)
    quest.max_per_character = 1
    quest.save(update_fields=["max_per_character"])
    give(character, item, 2)

    result = _ready_result(club, player, character)
    row = next(row for row in result["rows"] if row["key"] == "quests")
    assert row["label"] == "Turn in 1 quest"
    assert row["done"] is False

    # Turn in the quest through the real helper (spends items, creates completion)
    quest_turn_in(quest, character, player)
    result = _ready_result(club, player, character)
    row = next(row for row in result["rows"] if row["key"] == "quests")
    assert row["done"] is True
    assert row["label"] == "Turned in quests"


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_quests_row_absent_when_no_pending_and_no_evidence(club, player, character):
    _ended_session(club)
    result = _ready_result(club, player, character)
    assert all(row["key"] != "quests" for row in result["rows"])


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_quests_row_pending_never_done_while_pending(club, player, character, item, give, quest):
    _ended_session(club)
    give(character, item, 2)
    # Don't turn in - still pending
    QuestCompletion.objects.create(
        quest=quest, character=character, date=timezone.localdate() - timedelta(days=1)
    )
    result = _ready_result(club, player, character)
    row = next(row for row in result["rows"] if row["key"] == "quests")
    assert row["done"] is False  # work is still pending


# ---------------------------------------------------------------------------
# Downtime row
# ---------------------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_downtime_row_pending_then_done(club, player, character, downtime_action, downtime_entries):
    _ended_session(club)
    downtime_services.award([character], 1, note="test", by=player)
    result = _ready_result(club, player, character)
    row = next((row for row in result["rows"] if row["key"] == "downtime"), None)
    assert row is not None
    assert row["label"] == "Spend points on a downtime action"
    assert row["done"] is False

    # Spend the points through the real helper
    downtime_services.spend(character, downtime_action, player)
    result = _ready_result(club, player, character)
    row = next((row for row in result["rows"] if row["key"] == "downtime"), None)
    assert row is not None
    assert row["label"] == "Spent points"
    assert row["done"] is True


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_downtime_row_absent_unaffordable_no_evidence(
    club, player, character, downtime_action, downtime_entries
):
    # No downtime points -> balance 0, cost 1 -> not affordable, no SPEND evidence
    result = _ready_result(club, player, character)
    assert all(row["key"] != "downtime" for row in result["rows"])


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_downtime_row_pending_never_done_while_affordable(
    club, player, character, downtime_action, downtime_entries
):
    downtime_services.award([character], 5, note="test", by=player)
    # SPEND entry before ended session (evidence too old)
    _ended_session(club)
    DowntimePointEntry.objects.create(
        character=character,
        kind=DowntimePointEntry.Kind.SPEND,
        delta=-1,
        date=timezone.localdate() - timedelta(days=5),
    )
    result = _ready_result(club, player, character)
    row = next((row for row in result["rows"] if row["key"] == "downtime"), None)
    assert row["done"] is False


# ---------------------------------------------------------------------------
# Level-up row
# ---------------------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_level_up_row(club, player, character):
    character.xp = 50000
    character.level = 1
    character.save(update_fields=["xp", "level"])
    result = _ready_result(club, player, character)
    row = next((row for row in result["rows"] if row["key"] == "level_up"), None)
    assert row is not None
    assert row["label"] == "Level up"
    assert row["url"] == reverse("characters:edit", args=[club.slug, character.pk])
    assert row["done"] is False


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_level_up_row_absent_otherwise(club, player, character):
    character.xp = None
    character.save(update_fields=["xp"])
    result = _ready_result(club, player, character)
    assert all(row["key"] != "level_up" for row in result["rows"])


# ---------------------------------------------------------------------------
# Junk row
# ---------------------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_junk_row_pending_then_done(club, player, character, item):
    _ended_session(club)
    item.retired = False
    item.save(update_fields=["retired"])
    record(character, "award", [Line(item=item, quantity=5)], note="test", actor=player)
    set_junk(character, item, 3, player)

    result = _ready_result(club, player, character)
    row = next((row for row in result["rows"] if row["key"] == "junk"), None)
    assert row is not None
    assert row["label"] == "Sell 1 junk item"
    assert row["done"] is False

    # Sell the junk (negative quantity for sale)
    record(character, "sale", [Line(item=item, quantity=-5)], note="sold", actor=player)
    result = _ready_result(club, player, character)
    row = next((row for row in result["rows"] if row["key"] == "junk"), None)
    assert row is not None
    assert row["label"] == "Sold junk"
    assert row["done"] is True


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_junk_row_absent_no_junk_no_evidence(club, player, character):
    result = _ready_result(club, player, character)
    assert all(row["key"] != "junk" for row in result["rows"])


# ---------------------------------------------------------------------------
# Junk row: stall-listed junk
# ---------------------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_junk_row_done_when_open_stall_lists_all_junk(club, player, character, item, give):
    _ended_session(club)
    item.retired = False
    item.save(update_fields=["retired"])
    give(character, item, 5)
    set_junk(character, item, 3, player)
    character.shop_open = True
    character.save(update_fields=["shop_open"])

    result = _ready_result(club, player, character)
    row = next((row for row in result["rows"] if row["key"] == "junk"), None)
    assert row is not None
    assert row["done"] is True
    assert row["label"] == "Listed 3 junk items in your stall"
    # Parity: label count equals listed_quantity
    assert listed_quantity(character) == 3


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_junk_row_to_do_when_stall_closed(club, player, character, item, give):
    _ended_session(club)
    item.retired = False
    item.save(update_fields=["retired"])
    give(character, item, 5)
    set_junk(character, item, 3, player)
    character.shop_open = False
    character.save(update_fields=["shop_open"])

    result = _ready_result(club, player, character)
    row = next((row for row in result["rows"] if row["key"] == "junk"), None)
    assert row is not None
    assert row["done"] is False
    assert row["label"] == "Sell 1 junk item"


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_junk_row_to_do_when_partial_listing_due_to_held_items(club, player, character, item, give):
    _ended_session(club)
    item.retired = False
    item.save(update_fields=["retired"])
    # Own 5, hold 3 (e.g. pending trade), mark 3 as junk
    give(character, item, 5)
    set_junk(character, item, 3, player)
    character.shop_open = True
    character.save(update_fields=["shop_open"])
    # Hold 3 units - this simulates a pending trade/hold
    # The stall lists min(junk_qty, owned - held) = min(3, 5-3) = 2
    import ledger.services

    with patch.object(ledger.services._service, "held_items", return_value={item.pk: 3}):
        result = _ready_result(club, player, character)
        row = next((row for row in result["rows"] if row["key"] == "junk"), None)
        assert row is not None
        assert row["done"] is False
        # Only 1 type of junk, partially listed -> Sell 1 junk item
        assert row["label"] == "Sell 1 junk item"
        # listed_quantity should be 2 (only 2 units can be listed)
        assert listed_quantity(character) == 2


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_junk_row_done_when_some_sold_rest_listed(club, player, character, item, give):
    _ended_session(club)
    item.retired = False
    item.save(update_fields=["retired"])
    # Own 10, mark 5 as junk, sell 5, list remaining 5 in stall
    give(character, item, 10)
    set_junk(character, item, 5, player)
    # Sell 5 units (the non-junk portion)
    record(character, "sale", [Line(item=item, quantity=-5)], note="sold", actor=player)
    character.shop_open = True
    character.save(update_fields=["shop_open"])
    # Now owns 5, junk mark is 5, all 5 can be listed

    result = _ready_result(club, player, character)
    row = next((row for row in result["rows"] if row["key"] == "junk"), None)
    assert row is not None
    assert row["done"] is True
    assert row["label"] == "Listed 5 junk items in your stall"


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_junk_row_sell_count_is_unlisted_types(club, player, character, item, give):
    _ended_session(club)
    item2 = Item.objects.create(club=club, name="Junk B", value_cp=10, retired=False)
    item.retired = False
    item.save(update_fields=["retired"])
    give(character, item, 5)
    give(character, item2, 5)
    set_junk(character, item, 3, player)
    set_junk(character, item2, 2, player)
    character.shop_open = True
    character.save(update_fields=["shop_open"])
    # Hold all of item2 so only item1 is listed
    import ledger.services

    with patch.object(ledger.services._service, "held_items", return_value={item2.pk: 5}):
        result = _ready_result(club, player, character)
        row = next((row for row in result["rows"] if row["key"] == "junk"), None)
        assert row is not None
        assert row["done"] is False
        # Only item2 is unlisted (1 type)
        assert row["label"] == "Sell 1 junk item"


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_junk_row_back_to_todo_when_stall_closed_after_done(club, player, character, item, give):
    _ended_session(club)
    item.retired = False
    item.save(update_fields=["retired"])
    give(character, item, 5)
    set_junk(character, item, 3, player)
    character.shop_open = True
    character.save(update_fields=["shop_open"])

    # First: stall open -> done
    result = _ready_result(club, player, character)
    row = next((row for row in result["rows"] if row["key"] == "junk"), None)
    assert row["done"] is True
    assert row["label"] == "Listed 3 junk items in your stall"

    # Close stall
    character.shop_open = False
    character.save(update_fields=["shop_open"])

    # Fresh request -> back to todo
    result = _ready_result(club, player, character)
    row = next((row for row in result["rows"] if row["key"] == "junk"), None)
    assert row["done"] is False
    assert row["label"] == "Sell 1 junk item"


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_junk_row_progress_count_includes_stall_done(club, player, character, item, give):
    _upcoming_session(club)
    _ended_session(club)
    item.retired = False
    item.save(update_fields=["retired"])
    give(character, item, 5)
    set_junk(character, item, 3, player)
    character.shop_open = True
    character.save(update_fields=["shop_open"])

    result = _ready_result(club, player, character)
    # Junk row is done, RSVP row is pending (no RSVP yet)
    assert result["total"] == 2
    assert result["done_count"] == 1
    assert result["percent"] == 50


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_junk_row_done_without_ended_session(club, player, character, item, give):
    # No _ended_session, so no since_date
    item.retired = False
    item.save(update_fields=["retired"])
    give(character, item, 5)
    set_junk(character, item, 3, player)
    character.shop_open = True
    character.save(update_fields=["shop_open"])

    result = _ready_result(club, player, character)
    row = next((row for row in result["rows"] if row["key"] == "junk"), None)
    assert row is not None
    assert row["done"] is True
    assert row["label"] == "Listed 3 junk items in your stall"


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_query_count_no_query_per_row_with_stall(club, player, character, item, give, quest):
    _ended_session(club)
    _upcoming_session(club)
    give(character, item, 2)
    set_junk(character, item, 2, player)
    character.shop_open = True
    character.save(update_fields=["shop_open"])
    downtime_services.award([character], 5, note="test", by=player)
    character.char_class = "Fighter"
    character.save(update_fields=["char_class"])
    StartingEquipmentTemplate.objects.create(club=club, name="Default", is_active=True)

    bound = 40
    with CaptureQueriesContext(connection) as ctx:
        _ready_result(club, player, character)
    assert len(ctx.captured_queries) <= bound, f"too many queries: {len(ctx.captured_queries)}"

    # Add a second ready quest - row count grows without adding per-row queries
    second = Quest.objects.create(
        club=club, name="Second quest", start_date=timezone.localdate() - timedelta(days=7)
    )
    QuestRequirement.objects.create(quest=second, item=item, quantity=1)
    QuestReward.objects.create(quest=second, coins=10)
    give(character, item, 1)
    with CaptureQueriesContext(connection) as ctx:
        _ready_result(club, player, character)
    assert len(ctx.captured_queries) <= bound, f"too many queries: {len(ctx.captured_queries)}"


# ---------------------------------------------------------------------------
# Starting equipment row
# ---------------------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_starting_equipment_row(club, player, character):
    character.char_class = "Fighter"
    character.save(update_fields=["char_class"])
    StartingEquipmentTemplate.objects.create(club=club, name="Default", is_active=True)

    result = _ready_result(club, player, character)
    row = next((row for row in result["rows"] if row["key"] == "starting_equipment"), None)
    assert row is not None
    assert row["label"] == "Claim starting equipment"
    assert row["url"] == reverse("characters:detail", args=[club.slug, character.pk])


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_starting_equipment_row_absent(club, player, character):
    # Blank out class/background so the equipment row does not show
    character.char_class = ""
    character.background = ""
    character.save(update_fields=["char_class", "background"])
    StartingEquipmentTemplate.objects.create(club=club, name="Default", is_active=True)
    result = _ready_result(club, player, character)
    assert all(row["key"] != "starting_equipment" for row in result["rows"])

    character.char_class = "Fighter"
    character.starting_equipment_claimed = True
    character.save(update_fields=["char_class", "starting_equipment_claimed"])
    result = _ready_result(club, player, character)
    assert all(row["key"] != "starting_equipment" for row in result["rows"])


# ---------------------------------------------------------------------------
# Claim magic starting items row (story U194)
# ---------------------------------------------------------------------------


def _make_magic_character(club, player, level=5, claimed=True, dead=False, archived=False):
    owner = Membership.objects.get(user=player, club=club)
    return Character.objects.create(
        club=club,
        owner=owner,
        name="Ready Char",
        char_class="Fighter",
        background="Acolyte",
        level=level,
        starting_equipment_claimed=claimed,
        died_on=timezone.localdate() if dead else None,
        archived_at=timezone.now() if archived else None,
    )


def _make_magic_template(club):
    template = StartingEquipmentTemplate.objects.create(
        club=club, name="Magic Template", is_active=True
    )
    MagicEntitlement.objects.create(
        template=template, min_level=2, max_level=4, rarity="common", count=1
    )
    MagicEntitlement.objects.create(
        template=template, min_level=5, max_level=10, rarity="uncommon", count=1
    )
    return template


def _magic_row(result, club, character):
    row = next((row for row in result["rows"] if row["key"] == "magic_starting_items"), None)
    assert row is not None
    assert row["label"] == "Claim magic starting items"
    assert row["url"] == reverse(
        "starting_equipment:magic_step",
        kwargs={"club_slug": club.slug, "character_pk": character.pk},
    )
    assert row["done"] is False
    return row


@pytest.mark.django_db
@pytest.mark.story("U194")
def test_magic_row_shows_for_claimed_level_5_character_no_slots(club, player):
    _make_magic_template(club)
    character = _make_magic_character(club, player, level=5, claimed=True)
    result = _ready_result(club, player, character)
    _magic_row(result, club, character)


@pytest.mark.django_db
@pytest.mark.story("U194")
def test_magic_row_shows_with_open_slot(club, player):
    _make_magic_template(club)
    character = _make_magic_character(club, player, level=5, claimed=True)
    MagicStartingSlot.objects.create(
        character=character, rarity="uncommon", position=1, state="open"
    )
    result = _ready_result(club, player, character)
    _magic_row(result, club, character)


@pytest.mark.django_db
@pytest.mark.story("U194")
def test_magic_row_clears_when_all_slots_picked(club, player):
    _make_magic_template(club)
    character = _make_magic_character(club, player, level=5, claimed=True)
    item = Item.objects.create(club=club, name="Potion", value_cp=5000, rarity="uncommon")
    MagicStartingSlot.objects.create(
        character=character, rarity="uncommon", position=1, state="picked", item=item
    )
    result = _ready_result(club, player, character)
    assert all(row["key"] != "magic_starting_items" for row in result["rows"])


@pytest.mark.django_db
@pytest.mark.story("U194")
def test_magic_row_absent_at_level_1(club, player):
    _make_magic_template(club)
    character = _make_magic_character(club, player, level=1, claimed=True)
    result = _ready_result(club, player, character)
    assert all(row["key"] != "magic_starting_items" for row in result["rows"])


@pytest.mark.django_db
@pytest.mark.story("U194")
def test_magic_row_absent_with_no_template(club, player):
    character = _make_magic_character(club, player, level=5, claimed=True)
    result = _ready_result(club, player, character)
    assert all(row["key"] != "magic_starting_items" for row in result["rows"])


@pytest.mark.django_db
@pytest.mark.story("U194")
def test_magic_row_absent_when_gear_unclaimed_and_gear_exists(club, player):
    # Not claimed and regular claim would grant gear (level coins) -> step closed.
    template = StartingEquipmentTemplate.objects.create(
        club=club, name="Magic Template", is_active=True
    )
    MagicEntitlement.objects.create(
        template=template, min_level=5, max_level=10, rarity="uncommon", count=1
    )
    StartingEquipmentLevelCoins.objects.create(template=template, level=5, coins_cp=5000)
    character = _make_magic_character(club, player, level=5, claimed=False)
    MagicStartingSlot.objects.create(
        character=character, rarity="uncommon", position=1, state="open"
    )
    result = _ready_result(club, player, character)
    assert all(row["key"] != "magic_starting_items" for row in result["rows"])


@pytest.mark.django_db
@pytest.mark.story("U194")
def test_magic_row_absent_for_dead_character(club, player):
    _make_magic_template(club)
    character = _make_magic_character(club, player, level=5, claimed=True, dead=True)
    MagicStartingSlot.objects.create(
        character=character, rarity="uncommon", position=1, state="open"
    )
    result = _ready_result(club, player, character)
    assert all(row["key"] != "magic_starting_items" for row in result["rows"])


@pytest.mark.django_db
@pytest.mark.story("U194")
def test_magic_row_does_not_affect_regular_starting_equipment_row(club, player):
    StartingEquipmentTemplate.objects.create(club=club, name="Default", is_active=True)
    character = _make_magic_character(club, player, level=1, claimed=False)
    result = _ready_result(club, player, character)
    assert any(row["key"] == "starting_equipment" for row in result["rows"])
    assert all(row["key"] != "magic_starting_items" for row in result["rows"])


# ---------------------------------------------------------------------------
# Meter, done state and celebration
# ---------------------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_meter_and_done_text(club, player, character, login):
    _upcoming_session(club)
    PlayerRSVP.objects.create(
        session=PlaySession.objects.get(pk=1),
        member=_membership(player, club),
        answer="yes",
    )
    content = _dashboard_get(login, player, club).content.decode()
    # The "N of M done" count shows once: beside the progress bar, not in a
    # header badge. The <progress> aria-label keeps the accessible name.
    assert content.count(">1 of 1 done<") == 1
    assert "wm-ready-count" not in content
    assert 'aria-label="1 of 1 done"' in content
    assert 'value="1"' in content
    assert 'max="1"' in content
    assert "Done" in content


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_all_done_celebration_and_escaping(club, player, character, login):
    session = _upcoming_session(club, title="The <b>Whispering</b> Caves")
    PlayerRSVP.objects.create(session=session, member=_membership(player, club), answer="yes")
    content = _dashboard_get(login, player, club).content.decode()
    assert "Ready for The &lt;b&gt;Whispering&lt;/b&gt; Caves" in content
    assert 'class="wm-ready-banner"' in content
    assert 'class="wm-ready-spark"' in content


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_celebration_no_none_when_no_session(club, player, character, login):
    _ended_session(club)  # provides since_date

    # Make a quest ready, then turn it in through the real helper
    item = ItemFactory(club, "Quest item", 100)
    quest = Quest.objects.create(
        club=club, name="Test quest", start_date=timezone.localdate() - timedelta(days=7)
    )
    QuestRequirement.objects.create(quest=quest, item=item, quantity=1)
    QuestReward.objects.create(quest=quest, coins=100)
    record(character, "award", [Line(item=item, quantity=1)], note="test", actor=player)
    quest_turn_in(quest, character, player)

    # No upcoming session
    content = _dashboard_get(login, player, club).content.decode()
    assert "Ready for None" not in content
    assert "Ready for the next session" in content  # fallback


# ---------------------------------------------------------------------------
# Template and CSS hygiene
# ---------------------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_no_inline_style_and_reduced_motion():
    from pathlib import Path

    template = Path("templates/accounts/_dashboard_ready.html").read_text()
    assert "style=" not in template
    css = Path("static/css/sessions.css").read_text()
    assert "prefers-reduced-motion" in css


# ---------------------------------------------------------------------------
# Query count
# ---------------------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_query_count_no_query_per_row(club, player, character, item, give, quest):
    _ended_session(club)
    _upcoming_session(club)
    give(character, item, 2)
    set_junk(character, item, 2, player)
    downtime_services.award([character], 5, note="test", by=player)
    character.char_class = "Fighter"
    character.save(update_fields=["char_class"])
    StartingEquipmentTemplate.objects.create(club=club, name="Default", is_active=True)

    bound = 40
    with CaptureQueriesContext(connection) as ctx:
        _ready_result(club, player, character)
    assert len(ctx.captured_queries) <= bound, f"too many queries: {len(ctx.captured_queries)}"

    # Add a second ready quest - row count grows without adding per-row queries
    second = Quest.objects.create(
        club=club, name="Second quest", start_date=timezone.localdate() - timedelta(days=7)
    )
    QuestRequirement.objects.create(quest=second, item=item, quantity=1)
    QuestReward.objects.create(quest=second, coins=10)
    give(character, item, 1)
    with CaptureQueriesContext(connection) as ctx:
        _ready_result(club, player, character)
    assert len(ctx.captured_queries) <= bound, f"too many queries: {len(ctx.captured_queries)}"


# ---------------------------------------------------------------------------
# Partial endpoint
# ---------------------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_dashboard_partial_ready(club, player, character, login):
    _upcoming_session(club)
    c = login(player)
    resp = c.get(reverse("accounts:dashboard_partial", args=[club.slug, "ready"]))
    assert resp.status_code == 200

    # Hidden -> 404 for a club with no session and no rows.
    club2 = Club.objects.create(name="Empty", slug="empty")
    user2 = User.objects.create_user("e@example.com", password="pw", display_name="E")
    membership2 = Membership.objects.create(user=user2, club=club2)
    Character.objects.create(
        club=club2,
        owner=membership2,
        name="Eria",
        char_class="Fighter",
        species="Human",
        background="Soldier",
        level=1,
        max_hp=10,
        armor_class=12,
        strength=10,
        dexterity=14,
        constitution=12,
        intelligence=13,
        wisdom=15,
        charisma=11,
        description="Bold",
    )
    c.force_login(user2)
    resp = c.get(reverse("accounts:dashboard_partial", args=[club2.slug, "ready"]))
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# Character info rows
# ---------------------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_info_identity_row_blank_class_species_background(club, player, character):
    character.char_class = ""
    character.species = ""
    character.background = ""
    character.save(update_fields=["char_class", "species", "background"])
    result = _ready_result(club, player, character)
    row = next((r for r in result["rows"] if r["key"] == "info_identity"), None)
    assert row is not None
    assert row["label"] == "Choose your class, species and background"
    assert row["detail"] == "Missing: class, species, background"
    assert (
        row["url"] == reverse("characters:edit", args=[club.slug, character.pk]) + "#form-details"
    )
    assert row["done"] is False


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_info_identity_row_partial(club, player, character):
    character.char_class = ""
    character.species = "Human"
    character.background = ""
    character.save(update_fields=["char_class", "background"])
    result = _ready_result(club, player, character)
    row = next((r for r in result["rows"] if r["key"] == "info_identity"), None)
    assert row is not None
    assert row["detail"] == "Missing: class, background"


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_info_identity_row_absent_when_complete(club, player, character):
    result = _ready_result(club, player, character)
    assert all(r["key"] != "info_identity" for r in result["rows"])


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_info_stats_row_blank_level_hp_ac(club, player, character):
    character.level = None
    character.max_hp = None
    character.armor_class = None
    character.save(update_fields=["level", "max_hp", "armor_class"])
    result = _ready_result(club, player, character)
    row = next((r for r in result["rows"] if r["key"] == "info_stats"), None)
    assert row is not None
    assert row["label"] == "Set your level, HP and AC"
    assert row["detail"] == "Missing: level, HP, AC"
    assert (
        row["url"] == reverse("characters:edit", args=[club.slug, character.pk]) + "#form-details"
    )
    assert row["done"] is False


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_info_stats_row_ac_zero_is_set(club, player, character):
    character.level = None
    character.max_hp = None
    character.armor_class = 0
    character.save(update_fields=["level", "max_hp", "armor_class"])
    result = _ready_result(club, player, character)
    row = next((r for r in result["rows"] if r["key"] == "info_stats"), None)
    assert row is not None
    assert row["detail"] == "Missing: level, HP"


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_info_stats_row_only_hp_ac_missing_anchor_combat(club, player, character):
    character.level = 1
    character.max_hp = None
    character.armor_class = None
    character.save(update_fields=["level", "max_hp", "armor_class"])
    result = _ready_result(club, player, character)
    row = next((r for r in result["rows"] if r["key"] == "info_stats"), None)
    assert row is not None
    assert row["url"] == reverse("characters:edit", args=[club.slug, character.pk]) + "#form-combat"


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_info_stats_row_absent_when_complete(club, player, character):
    result = _ready_result(club, player, character)
    assert all(r["key"] != "info_stats" for r in result["rows"])


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_info_description_row_blank(club, player, character):
    character.description = ""
    character.pronouns = ""
    character.alignment = ""
    character.save(update_fields=["description", "pronouns", "alignment"])
    result = _ready_result(club, player, character)
    row = next((r for r in result["rows"] if r["key"] == "info_description"), None)
    assert row is not None
    assert row["label"] == "Write a short description"
    assert row["detail"] == "Also: pronouns, alignment"
    assert (
        row["url"]
        == reverse("characters:edit", args=[club.slug, character.pk]) + "#form-description"
    )
    assert row["done"] is False


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_info_description_row_only_description_blank(club, player, character):
    character.description = ""
    character.pronouns = "they/them"
    character.alignment = "Neutral"
    character.save(update_fields=["description", "pronouns", "alignment"])
    result = _ready_result(club, player, character)
    row = next((r for r in result["rows"] if r["key"] == "info_description"), None)
    assert row is not None
    assert row["detail"] is None


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_info_description_row_whitespace_blank(club, player, character):
    character.description = "   "
    character.pronouns = "they/them"
    character.alignment = "Neutral"
    character.save(update_fields=["description", "pronouns", "alignment"])
    result = _ready_result(club, player, character)
    row = next((r for r in result["rows"] if r["key"] == "info_description"), None)
    assert row is not None


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_info_description_row_absent_when_description_set(club, player, character):
    result = _ready_result(club, player, character)
    assert all(r["key"] != "info_description" for r in result["rows"])


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_complete_character_no_info_rows(club, player, character):
    result = _ready_result(club, player, character)
    info_keys = {r["key"] for r in result["rows"] if r["key"].startswith("info_")}
    assert info_keys == set()
    assert all(r["done"] is not True for r in result["rows"])


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_info_rows_two_row_cap_and_order(club, player, character):
    # All blank -> identity then stats (first two that apply)
    character.char_class = ""
    character.species = ""
    character.background = ""
    character.level = None
    character.max_hp = None
    character.armor_class = None
    character.description = ""
    character.save()
    result = _ready_result(club, player, character)
    info_keys = [r["key"] for r in result["rows"] if r["key"].startswith("info_")]
    assert info_keys == ["info_identity", "info_stats"]

    # Fill identity -> stats then description on next call
    character.char_class = "Fighter"
    character.species = "Human"
    character.background = "Soldier"
    character.save(update_fields=["char_class", "species", "background"])
    result = _ready_result(club, player, character)
    info_keys = [r["key"] for r in result["rows"] if r["key"].startswith("info_")]
    assert info_keys == ["info_stats", "info_description"]

    # Fill stats too -> only description remains
    character.level = 1
    character.max_hp = 10
    character.armor_class = 12
    character.save(update_fields=["level", "max_hp", "armor_class"])
    result = _ready_result(club, player, character)
    info_keys = [r["key"] for r in result["rows"] if r["key"].startswith("info_")]
    assert info_keys == ["info_description"]


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_info_rows_dead_character(club, player, character):
    character.died_on = timezone.localdate()
    character.save(update_fields=["died_on"])
    result = _ready_result(club, player, character)
    assert all(r["key"].startswith("info_") is False for r in result["rows"])


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_info_rows_archived_character(club, player, character):
    character.archived_at = timezone.now()
    character.save(update_fields=["archived_at"])
    result = _ready_result(club, player, character)
    assert all(r["key"].startswith("info_") is False for r in result["rows"])


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_info_rows_character_none(club, player):
    provider = get_provider("ready")
    result = provider.get_context(
        _provider_request(club, player), club, None, _membership(player, club)
    )
    assert all(r["key"].startswith("info_") is False for r in result["rows"])


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_info_rows_can_act_false(club, player, character, monkeypatch):
    from player_characters import life

    monkeypatch.setattr(life, "can_act", lambda c: False)
    result = _ready_result(club, player, character)
    assert all(r["key"].startswith("info_") is False for r in result["rows"])


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_info_rows_equipment_agreement(club, player, character):
    # Blank class and background with active template -> info row shows, no equipment row
    character.char_class = ""
    character.background = ""
    character.save(update_fields=["char_class", "background"])
    StartingEquipmentTemplate.objects.create(club=club, name="Default", is_active=True)
    result = _ready_result(club, player, character)
    info_keys = [r["key"] for r in result["rows"] if r["key"].startswith("info_")]
    assert "info_identity" in info_keys
    assert all(r["key"] != "starting_equipment" for r in result["rows"])

    # Set class -> equipment row appears
    character.char_class = "Fighter"
    character.save(update_fields=["char_class"])
    result = _ready_result(club, player, character)
    assert any(r["key"] == "starting_equipment" for r in result["rows"])


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_info_rows_card_shows_without_session(club, player, character, login):
    # No upcoming session, only info rows -> card still shows
    character.char_class = ""
    character.species = ""
    character.background = ""
    character.save(update_fields=["char_class", "species", "background"])
    content = _dashboard_get(login, player, club).content.decode()
    assert 'id="dashboard-card-ready"' in content
    assert "Choose your class, species and background" in content


# ---------------------------------------------------------------------------
# Ability score info row
# ---------------------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_info_abilities_row_names_blanks(club, player, character):
    character.wisdom = None
    character.charisma = None
    character.save(update_fields=["wisdom", "charisma"])
    result = _ready_result(club, player, character)
    row = next((r for r in result["rows"] if r["key"] == "info_abilities"), None)
    assert row is not None
    assert row["label"] == "Set your ability scores"
    assert row["detail"] == "Missing: wisdom, charisma"
    assert (
        row["url"] == reverse("characters:edit", args=[club.slug, character.pk]) + "#form-abilities"
    )
    assert row["done"] is False


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_info_abilities_row_hidden_when_all_set(club, player, character):
    # Six 10s (deliberate or not) hides the row: nothing is missing.
    result = _ready_result(club, player, character)
    assert all(r["key"] != "info_abilities" for r in result["rows"])


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_info_abilities_row_order_and_cap(club, player, character):
    # stats -> abilities -> description; the two-row cap drops description.
    character.level = None
    character.max_hp = None
    character.armor_class = None
    character.wisdom = None
    character.description = ""
    character.save()
    result = _ready_result(club, player, character)
    info_keys = [r["key"] for r in result["rows"] if r["key"].startswith("info_")]
    assert info_keys == ["info_stats", "info_abilities"]


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_info_abilities_row_never_done(club, player, character):
    character.wisdom = None
    character.save(update_fields=["wisdom"])
    result = _ready_result(club, player, character)
    row = next((r for r in result["rows"] if r["key"] == "info_abilities"), None)
    assert row is not None
    assert row["done"] is False


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_info_abilities_row_dead_character(club, player, character):
    character.died_on = timezone.localdate()
    character.wisdom = None
    character.save(update_fields=["died_on", "wisdom"])
    result = _ready_result(club, player, character)
    assert all(r["key"] != "info_abilities" for r in result["rows"])


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_info_abilities_row_archived_character(club, player, character):
    character.archived_at = timezone.now()
    character.wisdom = None
    character.save(update_fields=["archived_at", "wisdom"])
    result = _ready_result(club, player, character)
    assert all(r["key"] != "info_abilities" for r in result["rows"])


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_info_abilities_row_no_character(club, player):
    provider = get_provider("ready")
    result = provider.get_context(
        _provider_request(club, player), club, None, _membership(player, club)
    )
    assert all(r["key"] != "info_abilities" for r in result["rows"])


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_info_abilities_row_can_act_false(club, player, character, monkeypatch):
    from player_characters import life

    character.wisdom = None
    character.save(update_fields=["wisdom"])
    monkeypatch.setattr(life, "can_act", lambda c: False)
    result = _ready_result(club, player, character)
    assert all(r["key"] != "info_abilities" for r in result["rows"])


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def ItemFactory(club, name, value_cp):
    from items.models import Item

    return Item.objects.create(club=club, name=name, value_cp=value_cp)
