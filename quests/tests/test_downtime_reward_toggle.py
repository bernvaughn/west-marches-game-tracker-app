"""Quest downtime-point rewards held while downtime is off, paid on switch-on (U234, U235)."""

from datetime import timedelta

import pytest
from django.utils import timezone

from accounts.features import set_feature
from downtime.models import DowntimePointEntry
from quests import services
from quests.models import Quest, QuestCompletion, QuestRequirement, QuestReward

pytestmark = [pytest.mark.django_db, pytest.mark.story("U234"), pytest.mark.story("U235")]


def _make_quest(club, item, character, player, downtime_points=5):
    today = timezone.localdate()
    quest = Quest.objects.create(
        club=club,
        name="Pelts for the Tanner",
        start_date=today - timedelta(days=7),
    )
    QuestRequirement.objects.create(quest=quest, item=item, quantity=1)
    QuestReward.objects.create(quest=quest, downtime_points=downtime_points)
    return quest


@pytest.mark.story("U235")
def test_turn_in_while_off_holds_points(club, character, player, item, give):
    set_feature(club, "downtime", False)
    give(character, item, 1)
    quest = _make_quest(club, item, character, player)

    before = DowntimePointEntry.objects.count()
    services.turn_in(quest, character, player)

    # Completion and item/coin reward recorded
    assert QuestCompletion.objects.filter(quest=quest, character=character).count() == 1
    assert DowntimePointEntry.objects.count() == before  # no point entry
    # Downtime points held on the completion
    completion = QuestCompletion.objects.get(quest=quest, character=character)
    assert completion.held_downtime_points == 5


@pytest.mark.story("U235")
def test_switch_on_pays_held_quest_points_once(club, character, player, item, give):
    set_feature(club, "downtime", False)
    give(character, item, 1)
    quest = _make_quest(club, item, character, player)

    services.turn_in(quest, character, player)
    completion = QuestCompletion.objects.get(quest=quest, character=character)
    assert completion.held_downtime_points == 5
    assert DowntimePointEntry.objects.count() == 0

    # Switch downtime on: the hold is paid once
    set_feature(club, "downtime", True)
    entry = DowntimePointEntry.objects.get(character=character, delta=5)
    assert "Reward for quest Pelts for the Tanner" in entry.note
    assert entry.source == f"quest:{completion.pk}"
    completion.refresh_from_db()
    assert completion.held_downtime_points == 0

    # Toggle off and on again: nothing held, nothing more paid
    set_feature(club, "downtime", False)
    set_feature(club, "downtime", True)
    assert DowntimePointEntry.objects.filter(character=character, delta=5).count() == 1


@pytest.mark.story("U235")
def test_turn_in_while_on_pays_immediately(club, character, player, item, give):
    # Downtime on (default): reward paid at turn-in
    give(character, item, 1)
    quest = _make_quest(club, item, character, player)

    services.turn_in(quest, character, player)
    completion = QuestCompletion.objects.get(quest=quest, character=character)
    assert completion.held_downtime_points == 0
    assert DowntimePointEntry.objects.filter(character=character, delta=5).count() == 1
