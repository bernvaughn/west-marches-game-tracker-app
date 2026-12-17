import random
import threading
import time

import pytest
from django.db import OperationalError, connection

from accounts.models import Membership
from downtime import services as downtime
from downtime.models import DowntimePointEntry
from goals.giving import Capped, GiveError, finish_if_full, give
from goals.models import ClubGoal, GoalGift, GoalGiftItem
from ledger.models import LedgerEntry
from ledger.services import LedgerService, Line
from player_characters.models import Character

pytestmark = [pytest.mark.django_db]


@pytest.fixture
def rich(character, item, player):
    """The player's character holds 1000 cp, 5 Rope and 10 points."""
    LedgerService().record(character, "award", [Line(coins=1000), Line(item, 5)], actor=player)
    downtime.award(character, 10, kind="award")
    return character


@pytest.fixture
def goal(club, item, make_goal):
    return make_goal(club, coins=500, points=4, items={item: 3})


def counts():
    return (
        LedgerEntry.objects.count(),
        DowntimePointEntry.objects.count(),
        GoalGift.objects.count(),
        GoalGiftItem.objects.count(),
    )


@pytest.mark.story("U541")
def test_one_gift_writes_one_row_of_each(goal, rich, item, player):
    result = give(goal, rich, coins=200, items={item: 2}, points=3, by=player)
    gift = result.gift
    assert result.capped == [] and result.finished is False
    assert gift.ledger_entry.kind == "goal_gift"
    assert gift.ledger_entry.note == "Club goal: Rebuild the bridge"
    assert sorted(gift.ledger_entry.lines.values_list("coins", "quantity")) == [(-200, 0), (0, -2)]
    assert gift.point_entry.kind == "gift" and gift.point_entry.delta == -3
    assert gift.coins == 200 and gift.points == 3
    assert [(i.item, i.quantity) for i in gift.items.all()] == [(item, 2)]
    assert LedgerService().coin_balance(rich) == 800
    assert LedgerService().item_quantities(rich)[item.pk] == 3
    assert downtime.balance(rich) == 7
    assert counts() == (2, 2, 1, 1)


@pytest.mark.story("U541")
@pytest.mark.parametrize(
    "kwargs",
    [{"coins": 2000}, {"items": "rope"}, {"points": 50}],
    ids=["coins", "items", "points"],
)
def test_short_balance_writes_nothing(goal, rich, item, player, kwargs, make_goal, club):
    big = make_goal(club, "Big", coins=5000, points=100, items={item: 50})
    if kwargs.get("items") == "rope":
        kwargs = {"items": {item: 9}}
    before = counts()
    with pytest.raises(GiveError):
        give(big, rich, by=player, **kwargs)
    assert counts() == before


@pytest.mark.story("U541")
def test_short_points_after_coins_rolls_back_the_ledger(club, rich, item, player, make_goal):
    big = make_goal(club, "Big", coins=5000, points=100)
    before = counts()
    with pytest.raises(GiveError, match="downtime points"):
        give(big, rich, coins=100, points=50, by=player)
    assert counts() == before
    assert LedgerService().coin_balance(rich) == 1000


@pytest.mark.story("U541")
def test_gift_caps_at_what_remains(goal, rich, item, player, make_gift):
    make_gift(goal, rich, coins=200)
    result = give(goal, rich, coins=500, by=player)
    assert result.capped == [Capped("Coins", 500, 300)]
    assert result.gift.coins == 300
    assert LedgerService().coin_balance(rich) == 1000 - 300


@pytest.mark.story("U541")
def test_only_met_needs_gives_an_error(goal, rich, item, player, make_gift):
    make_gift(goal, rich, coins=500)
    before = counts()
    with pytest.raises(GiveError, match="already has everything"):
        give(goal, rich, coins=10, by=player)
    assert counts() == before


@pytest.mark.story("U541")
@pytest.mark.parametrize(
    "kwargs, text",
    [
        ({"coins": -1}, "below zero"),
        ({}, "Enter something"),
        ({"coins": 0, "points": 0}, "Enter something"),
    ],
)
def test_bad_amounts(goal, rich, player, kwargs, text):
    with pytest.raises(GiveError, match=text):
        give(goal, rich, by=player, **kwargs)


@pytest.mark.story("U541")
def test_item_the_goal_does_not_need(goal, rich, club, player):
    from items.models import Item

    other = Item.objects.create(club=club, name="Lamp", value_cp=1)
    before = counts()
    with pytest.raises(GiveError, match="does not need Lamp"):
        give(goal, rich, items={other: 1}, by=player)
    assert counts() == before


@pytest.mark.story("U541")
def test_another_users_character_is_refused_even_for_a_gm(goal, rich, game_master, other_player):
    before = counts()
    for user in (game_master, other_player):
        with pytest.raises(GiveError, match="only from your own"):
            give(goal, rich, coins=10, by=user)
    assert counts() == before


@pytest.mark.story("U541")
def test_deactivated_owner_is_refused(goal, rich, club, player):
    from django.utils import timezone

    Membership.objects.filter(user=player, club=club).update(deactivated_at=timezone.now())
    with pytest.raises(GiveError, match="only from your own"):
        give(goal, rich, coins=10, by=player)


@pytest.mark.story("U541")
def test_dead_and_archived_characters_are_refused(goal, rich, player):
    from django.utils import timezone

    Character.objects.filter(pk=rich.pk).update(died_on=timezone.localdate())
    with pytest.raises(GiveError, match="died"):
        give(goal, rich, coins=10, by=player)
    Character.objects.filter(pk=rich.pk).update(died_on=None, archived_at=timezone.now())
    with pytest.raises(GiveError, match="archived"):
        give(goal, rich, coins=10, by=player)
    assert counts() == (1, 1, 0, 0)


@pytest.mark.story("U541")
def test_another_clubs_character_is_refused(goal, other_club, player, django_user_model):
    user = django_user_model.objects.create_user("x@example.com", password="pw", display_name="X")
    owner = Membership.objects.create(user=user, club=other_club)
    foreign = Character.objects.create(club=other_club, owner=owner, name="Zed")
    with pytest.raises(GiveError, match="not in this club"):
        give(goal, foreign, coins=10, by=user)


@pytest.mark.story("U541")
@pytest.mark.parametrize("status, text", [("closed", "closed"), ("finished", "finished")])
def test_closed_and_finished_goals_are_refused(goal, rich, player, status, text):
    ClubGoal.objects.filter(pk=goal.pk).update(status=status)
    with pytest.raises(GiveError, match=text):
        give(goal, rich, coins=10, by=player)
    assert GoalGift.objects.count() == 0


@pytest.mark.story("U541")
def test_feature_off_is_refused(goal, rich, club, player, club_features_off):
    club_features_off(club, "goals")
    with pytest.raises(GiveError, match="turned off"):
        give(goal, rich, coins=10, by=player)


@pytest.mark.story("U541")
def test_points_refused_when_downtime_is_off(goal, rich, club, player, club_features_off):
    club_features_off(club, "downtime")
    with pytest.raises(GiveError, match="Downtime is off"):
        give(goal, rich, points=1, by=player)
    assert give(goal, rich, coins=10, by=player).gift.coins == 10


@pytest.mark.story("U542")
def test_the_gift_that_fills_the_goal_finishes_it_once(goal, rich, item, player):
    first = give(goal, rich, coins=500, items={item: 3}, by=player)
    assert first.finished is False
    last = give(goal, rich, points=4, by=player)
    assert last.finished is True
    goal.refresh_from_db()
    assert goal.status == "finished" and goal.finished_at
    assert finish_if_full(goal) is False
    with pytest.raises(GiveError, match="finished"):
        give(goal, rich, coins=1, by=player)


@pytest.mark.story("U542")
def test_a_goal_with_no_needs_never_finishes(club, make_goal):
    empty = make_goal(club, "Empty")
    assert finish_if_full(empty) is False


@pytest.mark.story("U542")
@pytest.mark.django_db(transaction=True)
def test_race_finishes_the_goal_exactly_once(club, make_goal, django_user_model):
    goal = make_goal(club, coins=300)
    users = []
    chars = []
    for n in range(5):
        user = django_user_model.objects.create_user(
            f"r{n}@example.com", password="pw", display_name=f"R{n}"
        )
        member = Membership.objects.create(user=user, club=club)
        char = Character.objects.create(club=club, owner=member, name=f"C{n}")
        LedgerService().record(char, "award", [Line(coins=300)], actor=user)
        users.append(user)
        chars.append(char)
    barrier = threading.Barrier(5)
    results = []
    errors = []

    def work(user, char):
        try:
            barrier.wait()
            for _ in range(200):
                try:
                    results.append(give(goal, char, coins=300, by=user))
                    return
                except OperationalError as exc:
                    if "locked" not in str(exc):
                        raise
                    time.sleep(random.uniform(0.001, 0.02))
                except GiveError as exc:
                    errors.append(str(exc))
                    return
        finally:
            connection.close()

    threads = [
        threading.Thread(target=work, args=(u, c)) for u, c in zip(users, chars, strict=True)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(results) == 1
    assert results[0].finished is True
    assert len(errors) == 4
    assert sum(g.coins for g in GoalGift.objects.all()) == 300
    assert ClubGoal.objects.get(pk=goal.pk).status == "finished"
