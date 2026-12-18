"""Tests for the hit point rows and the level reader."""

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from accounts.models import Club, Membership
from character_build import hit_points
from character_build.models import HitPointLevel, HitPointRule
from character_build.tests import hp_factories as factories
from character_options.models import CharacterClass
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("U742")]


@pytest.fixture
def owner(club, player):
    return Membership.objects.get(user=player, club=club)


def summary(character):
    return [
        (lv.class_name, lv.class_level, lv.method, lv.value, lv.pending)
        for lv in hit_points.levels(character)
    ]


def test_new_fighter_gets_full_die_then_pending_levels(club, owner):
    fighter = factories.new_fighter(club, owner, level=5)
    result = summary(fighter)
    assert result[0] == ("Fighter", 1, hit_points.FIRST, 10, False)
    assert result[1:] == [("Fighter", n, None, None, True) for n in range(2, 6)]
    assert len(hit_points.pending_levels(fighter)) == 4
    assert hit_points.levels(fighter)[0].first_level


def test_hand_fighter_has_hand_levels_and_nothing_pending(club, owner):
    fighter = factories.hand_fighter(club, owner, level=3, max_hp=28)
    assert hit_points.has_hand_number(fighter)
    assert summary(fighter) == [("Fighter", n, "hand", None, False) for n in (1, 2, 3)]
    assert hit_points.pending_levels(fighter) == []


def test_hand_fighter_with_a_new_level_row_keeps_hand_levels(club, owner):
    fighter = factories.hand_fighter(club, owner, level=4, max_hp=28)
    cls = fighter.class_option
    for level in (2, 3):
        factories.hp_row(fighter, cls, level, "hand")
    factories.hp_row(fighter, cls, 4, "fixed", 6)
    assert summary(fighter) == [
        ("Fighter", 1, "hand", None, False),
        ("Fighter", 2, "hand", None, False),
        ("Fighter", 3, "hand", None, False),
        ("Fighter", 4, "fixed", 6, False),
    ]


def test_rows_without_hand_row_mean_no_hand_number(club, owner):
    fighter = factories.hand_fighter(club, owner, level=2, max_hp=20)
    factories.hp_row(fighter, fighter.class_option, 2, "fixed", 6)
    assert not hit_points.has_hand_number(fighter)
    assert hit_points.levels(fighter)[0].method == hit_points.FIRST


def test_a_hand_row_keeps_the_hand_number(club, owner):
    fighter = factories.hand_fighter(club, owner, level=3, max_hp=20)
    factories.hp_row(fighter, fighter.class_option, 2, "hand")
    factories.hp_row(fighter, fighter.class_option, 3, "fixed", 6)
    assert hit_points.has_hand_number(fighter)
    assert hit_points.levels(fighter)[0].method == "hand"


def test_no_max_hp_is_no_hand_number(club, owner):
    assert not hit_points.has_hand_number(factories.new_fighter(club, owner))


def test_fighter_wizard_walks_each_class(club, owner):
    character = factories.fighter_wizard(club, owner)
    result = summary(character)
    assert [r[:2] for r in result] == [
        ("Fighter", 1),
        ("Fighter", 2),
        ("Fighter", 3),
        ("Wizard", 1),
        ("Wizard", 2),
    ]
    assert result[0][2] == hit_points.FIRST
    assert all(r[4] for r in result[1:])
    assert [lv.die for lv in hit_points.levels(character)] == [10, 10, 10, 6, 6]


def test_custom_first_class_has_no_die_and_nothing_pending(club, owner):
    character = Character.objects.create(
        club=club, owner=owner, name="Custom", char_class="Mystic", level=3
    )
    result = hit_points.levels(character)
    assert [lv.character_class for lv in result] == [None, None, None]
    assert [lv.pending for lv in result] == [False, False, False]
    assert result[0].die is None and result[0].value is None


def test_class_without_die_has_nothing_pending(club, owner):
    plain = CharacterClass.objects.create(club=club, name="Plain")
    character = Character.objects.create(
        club=club, owner=owner, name="P", char_class="Plain", class_option=plain, level=2
    )
    assert hit_points.pending_levels(character) == []


def test_blank_level_counts_as_one(club, owner):
    character = factories.new_fighter(club, owner, level=1)
    character.level = None
    assert len(hit_points.levels(character)) == 1


def test_fixed_value():
    assert [hit_points.fixed_value(d) for d in (6, 8, 10, 12)] == [4, 5, 6, 7]
    assert hit_points.fixed_value(None) is None


def test_rule_defaults_to_both(club):
    assert hit_points.rule_for(club) == "both"
    HitPointRule.objects.create(club=club, method="fixed")
    assert hit_points.rule_for(club) == "fixed"


def test_who_can_choose_and_correct(club, owner, player, game_master, club_admin, other_player):
    fighter = factories.new_fighter(club, owner)
    gm = Membership.objects.get(user=game_master, club=club)
    admin = Membership.objects.get(user=club_admin, club=club)
    other = Membership.objects.get(user=other_player, club=club)
    for member in (owner, gm, admin):
        assert hit_points.can_choose(member, fighter)
    assert not hit_points.can_choose(other, fighter)
    assert not hit_points.can_choose(None, fighter)
    assert hit_points.can_correct(gm, fighter)
    assert hit_points.can_correct(admin, fighter)
    assert not hit_points.can_correct(owner, fighter)
    assert not hit_points.can_correct(None, fighter)


def test_owner_cannot_choose_for_a_dead_character(club, owner):
    fighter = factories.new_fighter(club, owner)
    fighter.died_on = timezone.now().date()
    assert not hit_points.can_choose(owner, fighter)


def test_other_club_member_cannot_choose(club, owner):
    fighter = factories.new_fighter(club, owner)
    elsewhere = Club.objects.create(name="Elsewhere", slug="elsewhere")
    stranger = Membership.objects.create(user=owner.user, club=elsewhere, is_club_admin=True)
    assert not hit_points.can_choose(stranger, fighter)
    assert not hit_points.can_correct(stranger, fighter)


def test_a_level_has_one_row(club, owner):
    fighter = factories.new_fighter(club, owner)
    factories.hp_row(fighter, fighter.class_option, 2, "fixed", 6)
    with pytest.raises(IntegrityError), transaction.atomic():
        factories.hp_row(fighter, fighter.class_option, 2, "rolled", 3)
    assert HitPointLevel.objects.count() == 1
