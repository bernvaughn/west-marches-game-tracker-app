"""Tests of the hit point writers."""

from datetime import timedelta

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from accounts.models import Membership
from character_build import hit_points, hp_choices
from character_build.models import HitPointChange, HitPointLevel, HitPointRule
from character_build.tests import hp_factories as factories

pytestmark = [pytest.mark.django_db, pytest.mark.story("U745")]


class Fixed:
    """A fake rng that always rolls the same number."""

    def __init__(self, n):
        self.n = n

    def randint(self, low, high):
        return self.n


@pytest.fixture
def owner(club, player):
    return Membership.objects.get(user=player, club=club)


@pytest.fixture
def gm(club, game_master):
    return Membership.objects.get(user=game_master, club=club)


@pytest.fixture
def fighter(club, owner):
    return factories.new_fighter(club, owner, level=5)


def _picks(character, method, levels=(2, 3, 4, 5)):
    return [(character.class_option, n, method) for n in levels]


def _rule(club, method):
    HitPointRule.objects.update_or_create(club=club, defaults={"method": method})


def test_a_level_five_fighter_chooses_four_levels_at_once(fighter, owner):
    rows = hp_choices.choose(fighter, _picks(fighter, "fixed"), by=owner)
    assert [r.value for r in rows] == [6, 6, 6, 6]
    assert hit_points.pending_levels(fighter) == []
    assert HitPointChange.objects.filter(character=fighter).count() == 4


def test_a_roll_uses_the_dice_and_stays_in_the_history(fighter, owner):
    (row,) = hp_choices.choose(fighter, _picks(fighter, "roll", (2,)), by=owner, rng=Fixed(7))
    assert (row.method, row.value, row.die) == ("rolled", 7, 10)
    change = HitPointChange.objects.get(character=fighter)
    assert (change.new_method, change.new_value) == ("rolled", 7)


@pytest.mark.parametrize(("rule", "bad"), [("fixed", "roll"), ("roll", "fixed")])
def test_the_club_rule_limits_the_methods(club, fighter, owner, rule, bad):
    _rule(club, rule)
    with pytest.raises(ValidationError):
        hp_choices.choose(fighter, _picks(fighter, bad, (2,)), by=owner)
    assert not HitPointLevel.objects.exists()


def test_both_allows_either(club, fighter, owner):
    _rule(club, "both")
    hp_choices.choose(fighter, _picks(fighter, "fixed", (2,)), by=owner)
    hp_choices.choose(fighter, _picks(fighter, "roll", (3,)), by=owner)


def test_only_pending_levels_and_no_duplicates(fighter, owner):
    hp_choices.choose(fighter, _picks(fighter, "fixed", (2,)), by=owner)
    with pytest.raises(ValidationError):
        hp_choices.choose(fighter, _picks(fighter, "fixed", (2,)), by=owner)
    with pytest.raises(ValidationError):
        hp_choices.choose(fighter, _picks(fighter, "fixed", (1,)), by=owner)
    with pytest.raises(ValidationError):
        hp_choices.choose(fighter, _picks(fighter, "fixed", (3, 3)), by=owner)


def test_a_dead_character_blocks_the_owner_but_not_a_gm(fighter, owner, gm):
    fighter.died_on = timezone.localdate()
    fighter.save()
    with pytest.raises(ValidationError):
        hp_choices.choose(fighter, _picks(fighter, "fixed", (2,)), by=owner)
    hp_choices.choose(fighter, _picks(fighter, "fixed", (2,)), by=gm)


def test_another_player_cannot_choose(club, fighter, other_player):
    other = Membership.objects.get(user=other_player, club=club)
    with pytest.raises(ValidationError):
        hp_choices.choose(fighter, _picks(fighter, "fixed", (2,)), by=other)


def test_a_class_with_no_die_is_refused(club, fighter, owner):
    fighter.class_option.hit_die = None
    fighter.class_option.save()
    with pytest.raises(ValidationError):
        hp_choices.choose(fighter, _picks(fighter, "fixed", (2,)), by=owner)


def test_replace_and_restore_the_hand_number(club, owner):
    hand = factories.hand_fighter(club, owner, level=3, max_hp=28)
    rows = hp_choices.replace_hand(hand, _picks(hand, "fixed", (2, 3)), by=owner)
    hand.refresh_from_db()
    assert hand.max_hp is None and len(rows) == 2
    assert not hit_points.has_hand_number(hand)
    hp_choices.restore_hand(hand, by=owner)
    hand.refresh_from_db()
    assert hand.max_hp == 28
    assert hit_points.has_hand_number(hand)
    actions = set(HitPointChange.objects.values_list("action", flat=True))
    assert {"hand_replaced", "hand_restored"} <= actions


def test_replace_needs_every_hand_level(club, owner):
    hand = factories.hand_fighter(club, owner, level=3, max_hp=28)
    with pytest.raises(ValidationError):
        hp_choices.replace_hand(hand, _picks(hand, "fixed", (2,)), by=owner)
    hand.refresh_from_db()
    assert hand.max_hp == 28


def test_the_owner_cannot_restore_after_a_day(club, owner):
    hand = factories.hand_fighter(club, owner, level=2, max_hp=20)
    hp_choices.replace_hand(hand, _picks(hand, "fixed", (2,)), by=owner)
    hand.refresh_from_db()
    later = timezone.now() + timedelta(hours=25)
    assert not hp_choices.can_restore_hand(owner, hand, now=later)
    with pytest.raises(ValidationError):
        hp_choices.restore_hand(hand, by=owner, now=later)


@pytest.mark.story("U746")
class TestUndoClearSet:
    def test_the_owner_undoes_a_fixed_level_in_a_day(self, fighter, owner):
        (row,) = hp_choices.choose(fighter, _picks(fighter, "fixed", (2,)), by=owner)
        assert hp_choices.can_undo(owner, row)
        hp_choices.undo(row, by=owner)
        assert len(hit_points.pending_levels(fighter)) == 4
        assert HitPointChange.objects.filter(action="cleared").count() == 1

    def test_the_owner_cannot_undo_after_a_day(self, fighter, owner):
        (row,) = hp_choices.choose(fighter, _picks(fighter, "fixed", (2,)), by=owner)
        later = timezone.now() + timedelta(hours=25)
        assert not hp_choices.can_undo(owner, row, now=later)
        with pytest.raises(ValidationError):
            hp_choices.undo(row, by=owner, now=later)

    def test_a_roll_stands_for_the_owner(self, fighter, owner):
        (row,) = hp_choices.choose(fighter, _picks(fighter, "roll", (2,)), by=owner)
        assert not hp_choices.can_undo(owner, row)

    def test_staff_clear_needs_a_note(self, fighter, owner, gm):
        (row,) = hp_choices.choose(fighter, _picks(fighter, "roll", (2,)), by=owner)
        with pytest.raises(ValidationError):
            hp_choices.clear(row, by=gm, note=" ")
        hp_choices.clear(row, by=gm, note="Wrong die")
        assert not HitPointLevel.objects.exists()
        assert HitPointChange.objects.get(action="cleared").note == "Wrong die"

    def test_the_owner_cannot_clear(self, fighter, owner):
        (row,) = hp_choices.choose(fighter, _picks(fighter, "roll", (2,)), by=owner)
        with pytest.raises(ValidationError):
            hp_choices.clear(row, by=owner, note="x")

    def test_set_checks_range_and_note(self, fighter, gm):
        opt = fighter.class_option
        with pytest.raises(ValidationError):
            hp_choices.set_value(fighter, opt, 2, 11, by=gm, note="n")
        with pytest.raises(ValidationError):
            hp_choices.set_value(fighter, opt, 2, 0, by=gm, note="n")
        with pytest.raises(ValidationError):
            hp_choices.set_value(fighter, opt, 2, 5, by=gm, note="")
        row = hp_choices.set_value(fighter, opt, 2, 9, by=gm, note="Table roll")
        assert (row.method, row.value) == ("set", 9)

    def test_set_refuses_the_first_level_and_hand_levels(self, club, owner, gm):
        hand = factories.hand_fighter(club, owner, level=3)
        with pytest.raises(ValidationError):
            hp_choices.set_value(hand, hand.class_option, 1, 5, by=gm, note="n")
        with pytest.raises(ValidationError):
            hp_choices.set_value(hand, hand.class_option, 2, 5, by=gm, note="n")

    def test_a_hand_row_is_not_cleared_alone(self, club, owner, gm):
        hand = factories.hand_fighter(club, owner, level=2)
        row = factories.hp_row(hand, hand.class_option, 2, "hand")
        assert not hp_choices.can_undo(gm, row)
        with pytest.raises(ValidationError):
            hp_choices.clear(row, by=gm, note="n")
