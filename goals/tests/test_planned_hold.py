import datetime

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from downtime.models import DowntimeAction
from goals.models import GoalReward
from quests.models import Quest
from shops.models import Rotation, Shop
from shops.services import is_open, open_shops

pytestmark = [pytest.mark.django_db, pytest.mark.story("U870")]


def _shop(club):
    return Shop.objects.create(
        club=club,
        name="Held Shop",
        keeper_name="K",
        keeper_description="",
        color="parchment",
        silhouette="hooded_trader",
        building="general_store",
    )


def test_planned_row_saves_without_opened_at(club, make_goal):
    goal = make_goal(club)
    quest = Quest.objects.create(club=club, name="Q")
    row = GoalReward.objects.create(goal=goal, kind="quest", quest=quest, opened_at=None)
    row.refresh_from_db()
    assert row.opened_at is None


def test_second_planned_row_for_a_target_fails(club, make_goal):
    first, second = make_goal(club, "A"), make_goal(club, "B")
    quest = Quest.objects.create(club=club, name="Q")
    GoalReward.objects.create(goal=first, kind="quest", quest=quest, opened_at=None)
    with pytest.raises(IntegrityError), transaction.atomic():
        GoalReward.objects.create(goal=second, kind="quest", quest=quest, opened_at=None)


def test_opened_row_still_defaults_to_now(club, make_goal):
    quest = Quest.objects.create(club=club, name="Q")
    row = GoalReward.objects.create(goal=make_goal(club), kind="quest", quest=quest)
    assert row.opened_at is not None


@pytest.mark.parametrize("make", [Quest, DowntimeAction])
def test_held_target_is_never_live(club, make):
    held = make.objects.create(club=club, name="Held", held_by_goal=True)
    free = make.objects.create(club=club, name="Free")
    for offset in (-30, 0, 30):
        day = timezone.localdate() + datetime.timedelta(days=offset)
        assert held.status_on(day) == "held"
        assert not held.is_live_on(day)
        assert list(make.objects.live_on(day)) == [free]


def test_open_shops_leaves_out_a_planned_shop(club, make_goal):
    today = timezone.localdate()
    shop = _shop(club)
    rotation = Rotation.objects.create(
        club=club, name="R", open_date=today - datetime.timedelta(days=1)
    )
    rotation.shops.add(shop)
    assert is_open(shop, today)
    GoalReward.objects.create(goal=make_goal(club), kind="shop", shop=shop, opened_at=None)
    assert shop not in open_shops(club, today)
    assert not is_open(shop, today)
