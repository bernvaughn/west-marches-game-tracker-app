import pytest

from goals.models import ClubGoal, GoalGift, GoalGiftItem, GoalItemNeed


@pytest.fixture
def make_goal():
    def _make(club, name="Rebuild the bridge", *, coins=0, points=0, items=None, **kw):
        goal = ClubGoal.objects.create(
            club=club, name=name, coins_needed=coins, points_needed=points, **kw
        )
        for item, quantity in (items or {}).items():
            GoalItemNeed.objects.create(goal=goal, item=item, quantity=quantity)
        return goal

    return _make


@pytest.fixture
def make_gift():
    def _make(goal, character, *, coins=0, points=0, items=None, by=None):
        gift = GoalGift.objects.create(
            goal=goal, character=character, coins=coins, points=points, created_by=by
        )
        for item, quantity in (items or {}).items():
            GoalGiftItem.objects.create(gift=gift, item=item, quantity=quantity)
        return gift

    return _make
