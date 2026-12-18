"""Tests for the ability score services."""

import random
from datetime import timedelta

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from accounts.models import Membership
from character_build import ability_scores as svc
from character_build.models import AbilityRoll, AbilityScoreChange, ClubAbilityRules
from character_build.tests.ability_factories import (
    KEYS,
    ability_rules,
    assigned,
    owner_of,
    rolled,
)

pytestmark = [pytest.mark.django_db, pytest.mark.story("U733")]

ARRAY = dict(zip(KEYS, (15, 14, 13, 12, 10, 8), strict=True))


@pytest.fixture
def gm(club, game_master):
    return Membership.objects.get(user=game_master, club=club)


def test_rules_for_never_writes(club):
    got = svc.rules_for(club)
    assert (got.roll_formula, got.point_buy_budget, got.roll_on) == ("4d6kh3", 27, True)
    assert not ClubAbilityRules.objects.exists()
    ability_rules(club, point_buy_budget=20)
    assert svc.rules_for(club).point_buy_budget == 20


def test_owner_rolls_once(club, character, player):
    owner = owner_of(character)
    assert svc.can_roll(player, character)
    made = svc.roll(character, by=owner, rng=random.Random(4))
    assert len(made.totals) == 6 and len(made.results) == 6 and made.formula == "4d6kh3"
    assert not svc.can_roll(player, character)
    with pytest.raises(ValidationError):
        svc.roll(character, by=owner, note="again")
    assert AbilityRoll.objects.count() == 1


def test_a_gm_rolls_again_with_a_note(club, character, game_master, gm):
    svc.roll(character, by=owner_of(character), rng=random.Random(1))
    assert svc.can_roll(game_master, character)
    with pytest.raises(ValidationError):
        svc.roll(character, by=gm)
    again = svc.roll(character, by=gm, note="Bad luck")
    assert svc.latest_roll(character) == again and AbilityRoll.objects.count() == 2


def test_roll_off_blocks_the_owner_but_not_staff(club, character, player, game_master):
    ability_rules(club, roll_on=False)
    assert not svc.can_roll(player, character)
    assert svc.can_roll(game_master, character)


def test_methods_for_each_branch(club, character, player, other_player, game_master):
    assert svc.methods_for(game_master, character) == list(("roll", "array", "point_buy", "free"))
    assert svc.methods_for(other_player, character) == []
    assert svc.methods_for(player, character) == ["roll", "array", "point_buy", "free"]
    ability_rules(club, point_buy_on=False)
    assert svc.methods_for(player, character) == ["roll", "array", "free"]
    assert svc.methods_for(game_master, character)[2] == "point_buy"
    roll = rolled(character)
    assert svc.methods_for(player, character) == ["roll"]
    svc.assign(
        character,
        "roll",
        dict(zip(KEYS, (15, 14, 12, 11, 10, 8), strict=True)),
        by=owner_of(character),
        roll=roll,
    )
    assert svc.methods_for(player, character) == []


def test_hand_base_may_be_replaced_without_rolling(club, character, player):
    character.strength = 14
    character.save()
    assert svc.methods_for(player, character) == ["array", "point_buy", "free"]
    assert not svc.can_roll(player, character)


def test_a_dead_character_cannot_be_set_by_the_owner(club, character, player):
    character.died_on = timezone.localdate()
    character.save()
    assert svc.methods_for(player, character) == []


def test_assign_writes_scores_and_a_set_row(club, character):
    row = assigned(character)
    character.refresh_from_db()
    assert character.ability_method == "array"
    assert character.strength == 15 and character.charisma == 8
    assert (row.action, row.old_method, row.new_method) == ("set", "", "array")
    assert row.old_scores["strength"] is None and row.new_scores == ARRAY
    again = assigned(character, method="free", scores=dict.fromkeys(KEYS, 12))
    assert again.action == "changed" and again.old_method == "array"


def test_assign_refuses_a_stale_roll_and_needs_a_note_for_others(club, character, gm):
    old = rolled(character)
    new = rolled(character, totals=(18, 17, 16, 15, 14, 13))
    scores = dict(zip(KEYS, (15, 14, 12, 11, 10, 8), strict=True))
    with pytest.raises(ValidationError):
        svc.assign(character, "roll", scores, by=owner_of(character), roll=old)
    with pytest.raises(ValidationError):
        svc.assign(character, "array", ARRAY, by=gm)
    assert svc.assign(character, "array", ARRAY, by=gm, note="Fixed it")
    assert new


def test_assign_validates_the_scores(club, character):
    with pytest.raises(ValidationError):
        svc.assign(character, "array", dict.fromkeys(KEYS, 10), by=owner_of(character))
    character.refresh_from_db()
    assert character.ability_method == "" and not AbilityScoreChange.objects.exists()


def test_owner_undo_inside_and_after_24_hours(club, character, player, game_master, gm):
    assigned(character)
    assert svc.can_undo(player, character)
    late = timezone.now() + timedelta(hours=24, minutes=1)
    assert not svc.can_undo(player, character, now=late)
    assert svc.can_undo(game_master, character, now=late)
    svc.undo(character, by=owner_of(character))
    character.refresh_from_db()
    assert character.ability_method == "" and character.strength is None
    last = AbilityScoreChange.objects.first()
    assert last.action == "undone" and last.new_method == ""
    assert not svc.can_undo(player, character)
    with pytest.raises(ValidationError):
        svc.undo(character, by=gm)


def test_undo_keeps_the_roll_and_frees_it(club, character, player):
    roll = rolled(character)
    scores = dict(zip(KEYS, (15, 14, 12, 11, 10, 8), strict=True))
    svc.assign(character, "roll", scores, by=owner_of(character), roll=roll)
    svc.undo(character, by=owner_of(character))
    assert AbilityRoll.objects.count() == 1
    assert svc.methods_for(player, character) == ["roll"]


def test_a_dead_character_cannot_undo(club, character, player):
    assigned(character)
    character.died_on = timezone.localdate()
    character.save()
    assert not svc.can_undo(player, character)


def test_the_owner_cannot_undo_a_gms_change(club, character, player, gm):
    svc.assign(character, "array", ARRAY, by=gm, note="Set")
    assert not svc.can_undo(player, character)


def test_history_is_newest_first(club, character):
    rolled(character)
    assigned(character)
    kinds = [e["kind"] for e in svc.history(character)]
    assert kinds == ["change", "roll"]


def test_preview_writes_nothing(club, character):
    before = character.strength
    got = svc.preview(character, "array", ARRAY)
    assert {c.label for c in got} >= {"Strength"}
    character.refresh_from_db()
    assert character.strength == before and character.ability_method == ""


def test_purging_a_club_removes_its_rolls_and_score_changes(club, character):
    from django.db import connection

    from accounts.models import Club
    from core.club_purge import _plain, purge_club

    roll = rolled(character)
    scores = dict(zip(KEYS, (15, 14, 12, 11, 10, 8), strict=True))
    svc.assign(character, "roll", scores, by=owner_of(character), roll=roll)
    assert AbilityRoll.objects.exists() and AbilityScoreChange.objects.exists()
    Club.objects.filter(pk=club.pk).update(archived_at=timezone.now() - timedelta(days=31))
    purge_club(Club.objects.get(pk=club.pk))
    assert not Club.objects.filter(pk=club.pk).exists()
    assert not _plain(AbilityRoll).filter(character_id=character.pk).exists()
    assert not _plain(AbilityScoreChange).filter(character_id=character.pk).exists()
    connection.check_constraints()
