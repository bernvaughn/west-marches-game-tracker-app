"""Cross-feature rule: the quest-needed warning vanishes with quests off (U235).

The fix is at the source (``needed_by_open_quests`` and the ``quest_needs`` tag),
so every caller follows: sell-junk rows, shop sell confirm, inventory, sheet note,
and print session pack.
"""

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from ledger.services import Line, record
from player_characters.junk import set_junk
from quests.models import Quest, QuestRequirement
from quests.services import needed_by_open_quests
from quests.templatetags.quest_needs import quest_needs
from shops.models import Rotation, Shop
from shops.services.junk_selling import build_junk_rows

pytestmark = [pytest.mark.django_db, pytest.mark.story("U235")]


def _make_shop(club):
    shop = Shop.objects.create(
        club=club, name="Lantern", keeper_name="Marta", sell_percent=100, buy_percent=50
    )
    Rotation.objects.create(
        club=club, name="Always", open_date=timezone.localdate() - timedelta(days=7)
    ).shops.add(shop)
    return shop


def _make_quest(club, item):
    quest = Quest.objects.create(
        club=club,
        name="Pelts for the Tanner",
        start_date=timezone.localdate() - timedelta(days=7),
    )
    QuestRequirement.objects.create(quest=quest, item=item, quantity=2)
    return quest


# --- needed_by_open_quests ------------------------------------------------


def test_needed_by_open_quests_empty_when_quests_off(club, club_features_off, character, item):
    """With quests off, needed_by_open_quests returns {} even for a live quest."""
    club_features_off(club, "quests")
    _make_quest(club, item)
    assert needed_by_open_quests(character) == {}


def test_needed_by_open_quests_normal_when_quests_on(character, item, quest):
    """With quests on, the quest's needed item is returned."""
    assert needed_by_open_quests(character) == {item.pk: [quest]}


# --- quest_needs template tag ---------------------------------------------


def test_quest_needs_tag_empty_when_quests_off(club, club_features_off, character, item):
    """With quests off, the tag returns {} so the warning vanishes everywhere."""
    club_features_off(club, "quests")
    _make_quest(club, item)
    assert quest_needs(character) == {}


def test_quest_needs_tag_normal_when_quests_on(character, item, quest):
    """With quests on, the tag lists the quests needing each item."""
    assert quest_needs(character) == {item.pk: [quest.name]}


# --- sell junk rows / modal ----------------------------------------------


def test_sell_junk_modal_no_quest_warning_when_quests_off(
    login, player, club, club_features_off, character, item
):
    """With quests off, the sell-junk modal shows no quest-needed warning."""
    club_features_off(club, "quests")
    shop = _make_shop(club)
    record(character, "award", [Line(item=item, quantity=3)])
    set_junk(character, item, 3, player)
    _make_quest(club, item)  # a live quest needing the item

    body = (
        login(player)
        .get(reverse("shops:sell_junk", args=[club.slug, shop.pk]), HTTP_HX_REQUEST="true")
        .content.decode()
    )
    assert "is needed for the quest" not in body


def test_sell_junk_rows_ticked_by_default_when_quests_off(
    club, club_features_off, character, item, player
):
    """With quests off, every junk row is ticked by default (no quests to warn about)."""
    club_features_off(club, "quests")
    shop = _make_shop(club)
    record(character, "award", [Line(item=item, quantity=3)])
    set_junk(character, item, 3, player)
    _make_quest(club, item)

    rows = build_junk_rows(character, shop)
    assert len(rows) == 1
    assert rows[0]["ticked"] is True


def test_sell_junk_rows_not_ticked_when_quests_on(club, character, item, player):
    """With quests on and a live quest needing the item, the row is not pre-ticked."""
    shop = _make_shop(club)
    record(character, "award", [Line(item=item, quantity=3)])
    set_junk(character, item, 3, player)
    _make_quest(club, item)

    rows = build_junk_rows(character, shop)
    assert len(rows) == 1
    assert rows[0]["ticked"] is False
