"""Tests for the roll kept on the new-character form."""

import random

import pytest
from django.core.exceptions import ValidationError

from accounts.models import Membership
from character_build import ability_methods
from character_build import ability_scores as svc
from character_build.models import AbilityRoll, NewCharacterRoll
from character_build.tests.ability_factories import ability_rules, owner_of

pytestmark = [pytest.mark.django_db, pytest.mark.story("U788")]


@pytest.fixture
def gm(club, game_master):
    return Membership.objects.get(user=game_master, club=club)


def test_second_roll_returns_same_row(character):
    member = owner_of(character)
    first = svc.roll_new(member, rng=random.Random(1))
    again = svc.roll_new(member, rng=random.Random(2))
    assert again.pk == first.pk
    assert again.totals == first.totals
    assert NewCharacterRoll.objects.count() == 1
    assert len(first.totals) == 6
    assert svc.open_new_roll(member).pk == first.pk


def test_roll_off_refuses_player_and_gm(club, character, gm):
    ability_rules(club, roll_on=False)
    for member in (owner_of(character), gm):
        with pytest.raises(ValidationError, match="You cannot roll here."):
            svc.roll_new(member, rng=random.Random(1))
    assert not NewCharacterRoll.objects.exists()


def test_claim_copies_roll_and_frees_member(character):
    member = owner_of(character)
    open_roll = svc.roll_new(member, rng=random.Random(3))
    kept = svc.claim_new_roll(character, member)
    assert (kept.formula, kept.results, kept.totals, kept.at) == (
        open_roll.formula,
        open_roll.results,
        open_roll.totals,
        open_roll.at,
    )
    assert kept.by == member
    assert kept.note == "Rolled on the new-character form"
    open_roll.refresh_from_db()
    assert open_roll.character == character
    assert AbilityRoll.objects.filter(character=character).count() == 1
    assert svc.open_new_roll(member) is None
    next_roll = svc.roll_new(member, rng=random.Random(4))
    assert next_roll.pk != open_roll.pk


def test_claim_without_open_roll_returns_none(character):
    assert svc.claim_new_roll(character, owner_of(character)) is None
    assert not AbilityRoll.objects.exists()


def test_methods_for_new_same_for_player_and_gm(club, character, gm):
    ability_rules(club, array_on=False, free_on=True)
    player = svc.methods_for_new(owner_of(character))
    assert player == svc.methods_for_new(gm)
    assert "array" not in player
    assert player == [m for m in ability_methods.METHODS if m != "array"]
    assert player[-1] == "free"
