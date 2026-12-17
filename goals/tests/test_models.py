import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from downtime.models import DowntimeAction
from goals.models import GoalGift, GoalGiftItem, GoalItemNeed, GoalReward
from items.models import Item
from ledger.models import AppendOnlyError
from map.models import HexMap, Location, Tile
from quests.models import Quest
from shops.models import Shop

pytestmark = [pytest.mark.django_db, pytest.mark.story("U540")]


@pytest.fixture
def goal(club, make_goal):
    return make_goal(club)


@pytest.fixture
def targets(club):
    tile = Tile.objects.create(map=HexMap.objects.get_or_create(club=club)[0], q=9, r=9)
    return {
        "shop": Shop.objects.create(club=club, name="Smithy"),
        "quest": Quest.objects.create(club=club, name="Q"),
        "downtime_action": DowntimeAction.objects.create(club=club, name="D"),
        "location": Location.objects.create(tile=tile, name="Tower"),
    }


def _reward(goal, kind, **targets):
    with transaction.atomic():
        return GoalReward.objects.create(goal=goal, kind=kind, **targets)


def test_reward_needs_exactly_one_target(goal, targets):
    with pytest.raises(IntegrityError):
        _reward(goal, "shop")
    with pytest.raises(IntegrityError):
        _reward(goal, "shop", shop=targets["shop"], quest=targets["quest"])


def test_reward_kind_must_match_target(goal, targets):
    with pytest.raises(IntegrityError):
        _reward(goal, "quest", shop=targets["shop"])


@pytest.mark.parametrize(
    ("kind", "field"),
    [
        ("shop", "shop"),
        ("quest", "quest"),
        ("downtime", "downtime_action"),
        ("location", "location"),
    ],
)
def test_reward_opens_each_target_once(goal, targets, kind, field):
    _reward(goal, kind, **{field: targets[field]})
    with pytest.raises(IntegrityError):
        _reward(goal, kind, **{field: targets[field]})


def test_gift_rows_are_append_only(goal, character, item, make_gift):
    gift = make_gift(goal, character, coins=5, items={item: 1})
    gift_item = gift.items.get()
    gift.coins = 9
    with pytest.raises(AppendOnlyError):
        gift.save()
    with pytest.raises(AppendOnlyError):
        gift.delete()
    with pytest.raises(AppendOnlyError):
        GoalGift.objects.update(coins=1)
    with pytest.raises(AppendOnlyError):
        GoalGift.objects.all().delete()
    gift_item.quantity = 3
    with pytest.raises(AppendOnlyError):
        gift_item.save()
    with pytest.raises(AppendOnlyError):
        gift_item.delete()
    with pytest.raises(AppendOnlyError):
        GoalGiftItem.objects.update(quantity=1)
    with pytest.raises(AppendOnlyError):
        GoalGiftItem.objects.all().delete()


def test_item_need_is_unique_per_goal(goal, item):
    GoalItemNeed.objects.create(goal=goal, item=item, quantity=2)
    with pytest.raises(IntegrityError), transaction.atomic():
        GoalItemNeed.objects.create(goal=goal, item=item, quantity=1)


def test_item_need_quantity_is_positive(goal, item):
    with pytest.raises(IntegrityError), transaction.atomic():
        GoalItemNeed.objects.create(goal=goal, item=item, quantity=0)


def test_item_need_refuses_another_clubs_item(goal, other_club):
    foreign = Item.objects.create(club=other_club, name="Rope", value_cp=1)
    with pytest.raises(ValidationError):
        GoalItemNeed(goal=goal, item=foreign).clean()
