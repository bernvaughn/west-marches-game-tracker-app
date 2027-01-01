"""Tests for the Ready-for-the-next-session dashboard card (story U173)."""

import re
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from accounts import hints
from accounts.dashboard_providers import get_provider
from accounts.features import set_feature
from accounts.models import Club, Membership, User
from downtime import services as downtime_services
from downtime.models import DowntimeAction, DowntimeEntry, DowntimePointEntry
from items.models import Item
from ledger.services import Line, record
from play_sessions.models import PlayerRSVP, PlaySession
from player_characters.junk import set_junk
from player_characters.models import Character
from player_characters.player_shop import listed_rows
from quests.models import Quest, QuestCompletion, QuestRequirement, QuestReward
from quests.services import turn_in as quest_turn_in
from rewards.models import OutsideRewardsDismissal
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


def _ready_result_for(scenario, club, player, character, monkeypatch):
    """Apply a scenario (dead/archived/none/cannot_act) and return the ready result."""
    if scenario == "dead":
        character.died_on = timezone.localdate()
        character.save(update_fields=["died_on"])
    elif scenario == "archived":
        character.archived_at = timezone.now()
        character.save(update_fields=["archived_at"])
    elif scenario == "none":
        provider = get_provider("ready")
        return provider.get_context(
            _provider_request(club, player), club, None, _membership(player, club)
        )
    elif scenario == "cannot_act":
        from player_characters import life

        monkeypatch.setattr(life, "can_act", lambda c: False)
    return _ready_result(club, player, character)


# Override the shared blank `character` fixture with a complete one so existing
# tests do not suddenly gain info rows.
@pytest.fixture
def character(club, player):
    owner = Membership.objects.get(user=player, club=club)
    created = Character.objects.create(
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
        pronouns="she/her",
        alignment="NG",
    )
    OutsideRewardsDismissal.objects.create(character=created)
    return created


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

    assert provider.key == "ready"
    assert get_provider("quick_actions") is None
    assert provider.template == "accounts/_dashboard_ready.html"

    _upcoming_session(club)
    content = _dashboard_get(login, player, club).content.decode()
    assert 'id="dashboard-card-ready"' in content
    assert 'id="dashboard-card-quests"' not in content


# ---------------------------------------------------------------------------
# Hide rule
# ---------------------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_hidden_when_no_session_and_no_rows(club, player, character, login, club_features_off):
    club_features_off(club, "shops")
    hints.dismiss(_membership(player, club), "todo:describe", character)
    content = _dashboard_get(login, player, club).content.decode()
    root = re.search(r'<div\s+id="dashboard-card-ready"[^>]*>', content)
    assert root and re.search(r"\shidden\s*(>|\s)", root.group(0))

    c = login(player)
    resp = c.get(reverse("accounts:dashboard_partial", args=[club.slug, "ready"]))
    assert resp.status_code == 200
    assert re.search(r"\shidden\s*(>|\s)", re.search(r"<div[^>]*>", resp.content.decode()).group(0))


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
    assert row["label"] == "Spend your downtime points"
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
    assert row["url"] == (
        reverse("characters:detail", args=[club.slug, character.pk]) + "#level-up"
    )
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
    assert row["label"] == "1 item for sale in your stall"
    # Parity: label count equals the number of listed kinds
    assert len(listed_rows(character)) == 1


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
        # The listed quantity should be 2 (only 2 units can be listed)
        assert sum(r.quantity for r in listed_rows(character)) == 2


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
    assert row["label"] == "1 item for sale in your stall"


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
    assert row["label"] == "1 item for sale in your stall"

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
    assert row["label"] == "1 item for sale in your stall"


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

    bound = 43  # Include the club bonus amounts for the optional description.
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
    session = _upcoming_session(club)
    PlayerRSVP.objects.create(
        session=session,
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
# Partial endpoint
# ---------------------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.story("U173")
def test_dashboard_partial_ready(club, player, character, login):
    _upcoming_session(club)
    c = login(player)
    resp = c.get(reverse("accounts:dashboard_partial", args=[club.slug, "ready"]))
    assert resp.status_code == 200

    # An empty card still returns 200 (hidden root) so htmx can swap it.
    club2 = Club.objects.create(name="Empty", slug="empty")
    set_feature(club2, "shops", False)
    user2 = User.objects.create_user("e@example.com", password="pw", display_name="E")
    membership2 = Membership.objects.create(user=user2, club=club2)
    eria = Character.objects.create(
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
        pronouns="she/her",
        alignment="NG",
    )
    OutsideRewardsDismissal.objects.create(character=eria)
    hints.dismiss(membership2, "todo:describe", eria)
    c.force_login(user2)
    resp = c.get(reverse("accounts:dashboard_partial", args=[club2.slug, "ready"]))
    assert resp.status_code == 200
    assert " hidden" in resp.content.decode().split(">")[0] + resp.content.decode().split(">")[1]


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
@pytest.mark.parametrize("scenario", ["dead", "archived", "none", "cannot_act"])
def test_info_rows_suppressed_for_scenario(scenario, club, player, character, monkeypatch):
    if scenario != "none":
        character.wisdom = None
        character.save(update_fields=["wisdom"])
    result = _ready_result_for(scenario, club, player, character, monkeypatch)
    info_keys = {r["key"] for r in result["rows"] if r["key"].startswith("info_")}
    assert info_keys == set()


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
    assert row["url"] == reverse("character_build:abilities", args=[club.slug, character.pk])
    assert row["done"] is False


@pytest.mark.django_db
@pytest.mark.story("U735")
def test_info_abilities_row_opens_the_page(club, player, character, login):
    character.wisdom = None
    character.save(update_fields=["wisdom"])
    row = next(
        r for r in _ready_result(club, player, character)["rows"] if r["key"] == "info_abilities"
    )
    response = login(player).get(row["url"])
    assert response.status_code == 200
    assert "Ability scores" in response.content.decode()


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
@pytest.mark.parametrize("scenario", ["dead", "archived", "none", "cannot_act"])
def test_info_abilities_suppressed_for_scenario(scenario, club, player, character, monkeypatch):
    if scenario != "none":
        character.wisdom = None
        character.save(update_fields=["wisdom"])
    result = _ready_result_for(scenario, club, player, character, monkeypatch)
    assert all(r["key"] != "info_abilities" for r in result["rows"])


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def ItemFactory(club, name, value_cp):
    from items.models import Item

    return Item.objects.create(club=club, name=name, value_cp=value_cp)


# ---------------------------------------------------------------------------
# Level choices and rumour rows (U580)
# ---------------------------------------------------------------------------


@pytest.fixture
def open_choice(club, character):
    from character_options.models import CharacterClass, OptionFeature

    cls = CharacterClass.objects.create(club=club, name="Fighter")
    feature = OptionFeature.objects.create(
        club=club,
        character_class=cls,
        name="Boost",
        level=4,
        choice_kind="feat",
        choice_count=1,
        choice_from=["general"],
    )
    character.class_option = cls
    character.level = 4
    character.save()
    return feature


def _row(club, player, character, key):
    result = _ready_result(club, player, character)
    return next((r for r in result["rows"] if r["key"] == key), None)


@pytest.mark.django_db
@pytest.mark.story("U580")
def test_level_up_form_has_anchor_on_sheet(client, club, player, character, login):
    character.xp = 50000
    character.level = 1
    character.save(update_fields=["xp", "level"])
    url = reverse("characters:detail", args=[club.slug, character.pk])
    body = login(player).get(url).content.decode()
    assert 'id="level-up"' in body


@pytest.mark.django_db
@pytest.mark.story("U580")
@pytest.mark.story("U937")
def test_level_choices_row_open_and_waiting(club, player, character, open_choice):
    from character_build import choices

    row = _row(club, player, character, "level_choices")
    assert row["label"] == "Make your level choices"
    assert row["done"] is False
    assert row["url"] == reverse(
        "character_build:choices_deck", kwargs={"club_slug": club.slug, "pk": character.pk}
    )
    choices.defer_pick(character, open_choice, 0, None)
    assert _row(club, player, character, "level_choices") is None


@pytest.mark.django_db
@pytest.mark.story("U580")
def test_level_choices_row_absent_without_choices(club, player, character):
    assert _row(club, player, character, "level_choices") is None


@pytest.mark.django_db
@pytest.mark.story("U580")
def test_level_choices_row_done_after_pick(club, player, character, open_choice):
    from character_build.models import CharacterChoice
    from character_options.models import Feat

    _ended_session(club)
    feat = Feat.objects.create(club=club, name="Tough", category="general")
    CharacterChoice.objects.create(
        character=character, feature=open_choice, slot=0, feat=feat, chosen_at=timezone.now()
    )
    row = _row(club, player, character, "level_choices")
    assert row["label"] == "Made your level choices"
    assert row["done"] is True


@pytest.mark.django_db
@pytest.mark.story("U580")
def test_rumour_row_states(club, other_club, player, character):
    from play_sessions.models import Rumour, RumourInterest

    assert _row(club, player, character, "rumours") is None
    Rumour.objects.create(club=other_club, text="Elsewhere")
    assert _row(club, player, character, "rumours") is None
    closed = Rumour.objects.create(club=club, text="Old", closed=True)
    RumourInterest.objects.create(rumour=closed, membership=_membership(player, club))
    assert _row(club, player, character, "rumours") is None
    other = Rumour.objects.create(club=club, text="Strange lights")
    row = _row(club, player, character, "rumours")
    assert row["label"] == "Pick a rumor to chase"
    assert row["done"] is False
    assert row["url"] == reverse("play_sessions:rumour_board", kwargs={"club_slug": club.slug})
    gm = User.objects.create_user(email="gm2@example.com", password="x")
    gm_member = Membership.objects.create(user=gm, club=club)
    RumourInterest.objects.create(rumour=other, membership=gm_member)
    assert _row(club, player, character, "rumours")["done"] is False
    RumourInterest.objects.create(rumour=other, membership=_membership(player, club))
    row = _row(club, player, character, "rumours")
    assert row["label"] == "Picked a rumor to chase"
    assert row["done"] is True


@pytest.mark.django_db
@pytest.mark.story("U580")
def test_rumour_row_absent_when_sessions_off(club, player, character):
    from play_sessions.models import Rumour

    Rumour.objects.create(club=club, text="Hook")
    with patch("accounts.dashboard_ready.enabled_features", return_value=[]):
        assert _row(club, player, character, "rumours") is None


@pytest.mark.django_db
@pytest.mark.story("U580")
def test_todo_count_counts_new_rows(club, player, character, open_choice):
    from accounts.dashboard_ready import todo_count
    from play_sessions.models import Rumour

    Rumour.objects.create(club=club, text="Hook")
    request = _provider_request(club, player)
    result = _ready_result(club, player, character)
    keys = {r["key"] for r in result["rows"]}
    assert {"level_choices", "rumours"} <= keys
    expected = sum(1 for r in result["rows"] if not r["done"])
    assert todo_count(request, club, character, _membership(player, club)) == expected


@pytest.mark.django_db
@pytest.mark.story("U630")
def test_level_choices_row_counts_a_pending_parts_card(club, player, character):
    from character_build.tests.test_numbers import grant
    from character_options.models import CharacterClass

    fighter = CharacterClass.objects.create(club=club, name="Fighter")
    character.class_option = fighter
    character.level = 1
    character.save()
    character.fighter = fighter
    grant(
        club,
        character,
        [{"target": "skill", "key": "choice", "choose": {"count": 2}, "amount": "proficient"}],
        name="Skilled",
    )
    row = _row(club, player, character, "level_choices")
    assert row is not None and row["done"] is False


@pytest.mark.django_db
@pytest.mark.story("U630")
def test_a_background_ability_choice_adds_no_row_on_hand_scores(club, player, character):
    from character_options.effects import normalize
    from character_options.models import Background, OptionFeature

    background = Background.objects.create(club=club, name="Acolyte")
    character.background_option = background
    character.save()
    OptionFeature.objects.create(
        club=club,
        background=background,
        name="Background scores",
        level=1,
        effects=normalize(
            [
                {
                    "target": "ability",
                    "key": "choice",
                    "choose": {"count": 2, "same_max": 2},
                    "amount": "fixed",
                    "value": 1,
                }
            ]
        ),
    )
    assert _row(club, player, character, "level_choices") is None


# ---------------------------------------------------------------------------
# Optional "Buy healing potions" row (U692)
# ---------------------------------------------------------------------------


@pytest.fixture
def potions_on(monkeypatch):
    monkeypatch.setattr("accounts.dashboard_ready.has_healing_potions", lambda *a: True)


@pytest.mark.django_db
@pytest.mark.story("U692")
def test_optional_potions_row_shows(club, player, character, potions_on):
    result = _ready_result(club, player, character)
    url = reverse("accounts:quick_action_buy_potions", args=[club.slug])
    row = next(r for r in result["optional_rows"] if r["key"] == "buy_potions")
    assert row["optional"] is True
    assert row["label"] == "Buy healing potions"
    assert row["modal_url"] == url
    assert all(r["key"] != "buy_potions" for r in result["rows"])


@pytest.mark.django_db
@pytest.mark.story("U692")
def test_optional_row_is_not_counted(club, player, character, potions_on):
    from accounts.dashboard_ready import todo_count

    before = _ready_result(club, player, character)
    request = _provider_request(club, player)
    counted = sum(1 for r in before["rows"] if not r["done"])
    assert todo_count(request, club, character, _membership(player, club)) == counted
    assert before["total"] == len(before["rows"])
    assert before["done_count"] == sum(1 for r in before["rows"] if r["done"])


@pytest.mark.django_db
@pytest.mark.story("U692")
def test_optional_row_renders_and_old_link_is_gone(club, player, character, potions_on, login):
    url = reverse("accounts:quick_action_buy_potions", args=[club.slug])
    html = _dashboard_get(login, player, club).content.decode()
    root = re.search(r'<div\s+id="dashboard-card-ready"[^>]*>', html)
    assert root and not re.search(r"\shidden\s*(>|\s)", root.group(0))
    assert "Optional" in html
    assert "Buy healing potions" in html
    assert f'hx-get="{url}"' in html
    assert "Buy potions" not in html
    assert "<progress" not in html


@pytest.mark.django_db
@pytest.mark.story("U838")
def test_ready_card_root_disinherits_swap(club, player, character, potions_on, login):
    """Modal triggers inside the card must not inherit the root's outerHTML swap."""
    html = _dashboard_get(login, player, club).content.decode()
    root = re.search(r'<div\s+id="dashboard-card-ready"[^>]*>', html, re.S)
    assert root
    assert 'hx-swap="outerHTML"' in root.group(0)
    assert 'hx-disinherit="hx-swap"' in root.group(0)


@pytest.mark.django_db
@pytest.mark.story("U692")
def test_optional_row_absent_without_potions(
    club, player, character, monkeypatch, login, club_features_off
):
    club_features_off(club, "shops")
    monkeypatch.setattr("accounts.dashboard_ready.has_healing_potions", lambda *a: False)
    hints.dismiss(_membership(player, club), "todo:describe", character)
    assert _ready_result(club, player, character)["optional_rows"] == []
    content = _dashboard_get(login, player, club).content.decode()
    root = re.search(r'<div\s+id="dashboard-card-ready"[^>]*>', content)
    assert root and re.search(r"\shidden\s*(>|\s)", root.group(0))


@pytest.mark.django_db
@pytest.mark.story("U729")
def test_info_stats_row_worked_ac_counts_as_set(club, player, character):
    from character_ac.tests.factories import set_method

    character.level = 1
    character.max_hp = 10
    character.armor_class = None
    character.save(update_fields=["level", "max_hp", "armor_class"])
    set_method(character, "worked")
    result = _ready_result(club, player, character)
    row = next((r for r in result["rows"] if r["key"] == "info_stats"), None)
    assert row is None or "AC" not in row["detail"]


# ---------------------------------------------------------------------------
# Town pointer row and downtime row (U924)
# ---------------------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.story("U924")
def test_town_row_points_at_the_town_and_is_not_a_todo(club, player, character):
    result = _ready_result(club, player, character)
    (row,) = result["pointer_rows"]
    assert row["label"] == "Visit the Town"
    assert row["detail"].startswith("You have ")
    assert row["url"] == reverse("shops:index", args=[club.slug])
    assert result["total"] == 0
    assert not any(r["key"] == "town" for r in result["rows"])


@pytest.mark.django_db
@pytest.mark.story("U924")
def test_town_row_absent_when_shops_off(club, player, character, club_features_off):
    club_features_off(club, "shops")
    assert _ready_result(club, player, character)["pointer_rows"] == []


@pytest.mark.django_db
@pytest.mark.story("U924")
def test_downtime_row_follows_the_balance(club, player, character):
    result = _ready_result(club, player, character)
    assert not any(r["key"] == "downtime" for r in result["rows"])
    downtime_services.award([character], 2, note="test", by=player)
    row = next(r for r in _ready_result(club, player, character)["rows"] if r["key"] == "downtime")
    assert row["label"] == "Spend your downtime points"
    assert row["detail"] == "You have 2 downtime points."
    assert row["done"] is False


@pytest.mark.django_db
@pytest.mark.story("U924")
def test_downtime_row_is_first_and_hidden_when_downtime_off(
    club, player, character, club_features_off
):
    _upcoming_session(club)
    downtime_services.award([character], 1, note="test", by=player)
    rows = _ready_result(club, player, character)["rows"]
    assert rows[0]["key"] == "downtime"
    assert any(r["key"] == "rsvp" for r in rows)
    club_features_off(club, "downtime")
    rows = _ready_result(club, player, character)["rows"]
    assert not any(r["key"] == "downtime" for r in rows)


@pytest.mark.django_db
@pytest.mark.story("U924")
def test_dashboard_shows_town_before_downtime(club, player, character):
    downtime_services.award([character], 1, note="test", by=player)
    html = _dashboard_partial_html(club, player)
    assert html.index("Visit the Town") < html.index("Spend your downtime points")


def _dashboard_partial_html(club, player):
    from django.test import Client

    client = Client()
    client.force_login(player)
    resp = client.get(reverse("accounts:dashboard_partial", args=[club.slug, "ready"]))
    assert resp.status_code == 200
    return resp.content.decode()


@pytest.mark.django_db
@pytest.mark.story("U924")
def test_junk_tiles_hidden_without_junk(club, player, character, login):
    content = login(player).get(reverse("accounts:player_dashboard", args=[club.slug]))
    html = content.content.decode()
    assert "Junk Items" not in html
    assert "Junk Value" not in html


@pytest.mark.django_db
@pytest.mark.story("U986")
def test_town_row_coin_amount_has_unit_markup(club, player, character):
    (row,) = _ready_result(club, player, character)["pointer_rows"]
    assert row["detail"].startswith("You have ")
    assert "wm-coin-unit" in row["detail"]


# ---------------------------------------------------------------------------
# Rumour row can be dismissed (U1305-U1306, U1309)
# ---------------------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.story("U1305")
def test_rumour_not_now_hides_row_for_that_member(club, player, character, game_master):
    from accounts import hints
    from play_sessions.models import Rumour

    Rumour.objects.create(club=club, text="Strange lights")
    row = _row(club, player, character, "rumours")
    assert row["dismiss_key"] == "todo:rumours"
    assert row["dismiss_label"] == "Not now"
    hints.dismiss(_membership(player, club), "todo:rumours")
    assert _row(club, player, character, "rumours") is None
    assert hints.dismissed_at(_membership(game_master, club), "todo:rumours") is None


@pytest.mark.django_db
@pytest.mark.story("U1305")
def test_done_rumour_row_has_no_dismiss(club, player, character):
    from accounts import hints
    from play_sessions.models import Rumour, RumourInterest

    rumour = Rumour.objects.create(club=club, text="Strange lights")
    RumourInterest.objects.create(rumour=rumour, membership=_membership(player, club))
    hints.dismiss(_membership(player, club), "todo:rumours")
    row = _row(club, player, character, "rumours")
    assert row["done"] is True
    assert "dismiss_key" not in row


@pytest.mark.django_db
@pytest.mark.story("U1306")
def test_new_rumour_brings_row_back(club, player, character):
    from accounts import hints
    from accounts.models import HintDismissal
    from play_sessions.models import Rumour

    Rumour.objects.create(club=club, text="Old")
    hints.dismiss(_membership(player, club), "todo:rumours")
    HintDismissal.objects.update(dismissed_at=timezone.now() + timedelta(hours=1))
    assert _row(club, player, character, "rumours") is None
    HintDismissal.objects.update(dismissed_at=timezone.now() - timedelta(hours=1))
    assert _row(club, player, character, "rumours") is not None


@pytest.mark.django_db
@pytest.mark.story("U1309")
def test_rumour_row_renders_dismiss_and_list_can_finish(club, player, character, login):
    from accounts import hints
    from play_sessions.models import Rumour

    session = _upcoming_session(club)
    PlayerRSVP.objects.create(session=session, member=_membership(player, club), answer="yes")
    Rumour.objects.create(club=club, text="Strange lights")
    html = _dashboard_partial_html(club, player)
    assert 'data-hint="todo:rumours"' in html
    assert 'name="key" value="todo:rumours"' in html
    assert "Not now" in html
    hints.dismiss(_membership(player, club), "todo:rumours")
    assert _ready_result(club, player, character)["all_done"] is True
    assert 'class="wm-ready-banner"' in _dashboard_partial_html(club, player)


@pytest.mark.django_db
@pytest.mark.story("U1309")
def test_dismiss_hint_htmx_triggers_todo_reload(club, player, login):
    c = login(player)
    resp = c.post(
        reverse("accounts:dismiss_hint", args=[club.slug]),
        {"key": "todo:rumours"},
        HTTP_HX_REQUEST="true",
    )
    assert resp.status_code == 200
    assert resp["HX-Trigger"] == "todoChanged"


@pytest.mark.django_db
@pytest.mark.story("U2484")
def test_describe_is_optional_and_dismissible(club, player, character, login):
    text = "Still to do: appearance and personality. Earn up to 2 downtime points."
    base = reverse("characters:setup_about", args=[club.slug, character.pk])
    character.height_in = 60
    character.save()
    ready = _ready_result(club, player, character)
    row = next(row for row in ready["optional_rows"] if row["key"] == "describe")
    assert row["label"] == "Describe your character"
    assert row["detail"] == text
    assert row["optional"] and not row["done"]
    assert row["url"] == base + "#form-appearance"
    assert ready["total"] == len(ready["rows"])
    assert all(item["key"] != "describe" for item in ready["rows"])
    html = _dashboard_get(login, player, club).content.decode()
    assert text in html
    assert "<span>Done</span>" not in html.split('data-hint="todo:describe"')[1]

    character.physical_description = "x" * 20
    character.weight_lb = 150
    character.save()
    ready = _ready_result(club, player, character)
    row = next(row for row in ready["optional_rows"] if row["key"] == "describe")
    assert row["detail"] == "Still to do: personality. Earn 1 downtime point."
    assert row["url"] == base + "#form-personality"
    row_key = row["dismiss_key"]
    response = login(player).post(
        reverse("accounts:dismiss_hint", args=[club.slug]),
        {"key": row_key, "character": character.pk},
    )
    assert response.status_code == 302
    assert "Describe your character" not in _dashboard_get(login, player, club).content.decode()
    assert not hints.dismissed_at(_membership(player, club), "todo:describe")


@pytest.mark.django_db
@pytest.mark.story("U2484")
def test_describe_row_hidden_when_both_parts_filled(club, player, character):
    for field in ("bonds", "ideals", "flaws", "personality_traits"):
        setattr(character, field, "y" * 10)
    character.height_in = 60
    character.weight_lb = 150
    character.physical_description = "x" * 20
    character.save()
    ready = _ready_result(club, player, character)
    assert all(row["key"] != "describe" for row in ready["optional_rows"])


@pytest.mark.django_db
@pytest.mark.story("U2484")
def test_describe_row_without_points_when_bonus_off(club, player, character):
    from play_sessions.models import SessionSettings

    SessionSettings.objects.create(club=club, appearance_bonus_points=0, personality_bonus_points=0)
    ready = _ready_result(club, player, character)
    row = next(row for row in ready["optional_rows"] if row["key"] == "describe")
    assert row["detail"] == "Still to do: appearance and personality."
