"""Tests for the coin range contract (C1): constraints, candidates, rolling, formatting."""

from __future__ import annotations

import random
import sqlite3

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from items.coin_range import (
    coin_candidates,
    format_coin_range,
    roll_coins,
    validate_coin_range,
)
from items.containers import validate_container_config
from items.models import ContainerOpening, Item
from items.tests.factories import make_coin_bag, make_container
from ledger.models import LedgerEntry

pytestmark = [pytest.mark.story("C1"), pytest.mark.django_db]


# ---------------------------------------------------------------------------
# DB constraints
# ---------------------------------------------------------------------------


def _item(club, **kw):
    defaults = {"club": club, "name": "Item", "is_container": True}
    defaults.update(kw)
    return Item.objects.create(**defaults)


def expect_integrity_error(fn):
    with pytest.raises((IntegrityError, sqlite3.IntegrityError)):
        with transaction.atomic():
            fn()


def test_constraint_both_or_neither(club):
    # Both None: OK.
    _item(club, coins_min_cp=None, coins_max_cp=None)
    # Both set: OK.
    _item(club, coins_min_cp=100, coins_max_cp=500)
    # Only min: fails.
    expect_integrity_error(lambda: _item(club, coins_min_cp=100, coins_max_cp=None))
    # Only max: fails.
    expect_integrity_error(lambda: _item(club, coins_min_cp=None, coins_max_cp=500))


def test_constraint_max_ge_min(club):
    _item(club, coins_min_cp=100, coins_max_cp=500)
    _item(club, coins_min_cp=100, coins_max_cp=100)
    expect_integrity_error(lambda: _item(club, coins_min_cp=500, coins_max_cp=100))


def test_constraint_max_ge_1(club):
    _item(club, coins_min_cp=0, coins_max_cp=1)
    expect_integrity_error(lambda: _item(club, coins_min_cp=0, coins_max_cp=0))


def test_constraint_round_ge_1(club):
    _item(club, coins_min_cp=100, coins_max_cp=500, coins_round_cp=1)
    expect_integrity_error(
        lambda: _item(club, coins_min_cp=100, coins_max_cp=500, coins_round_cp=0)
    )


def test_constraint_round_needs_range(club):
    _item(club, coins_min_cp=100, coins_max_cp=500, coins_round_cp=25)
    expect_integrity_error(
        lambda: _item(club, coins_min_cp=None, coins_max_cp=None, coins_round_cp=25)
    )


def test_valid_shapes_save(club):
    # min = 0 is OK.
    _item(club, coins_min_cp=0, coins_max_cp=100)
    # min = max is OK.
    _item(club, coins_min_cp=100, coins_max_cp=100)
    # step alone with a range is OK.
    _item(club, coins_min_cp=100, coins_max_cp=500, coins_round_cp=25)


def test_container_opening_coins_cp_defaults_to_zero(club, character):
    container = make_container(club)
    entry = LedgerEntry.objects.create(
        club=club, character=character, kind=LedgerEntry.Kind.OPENED, note="test"
    )
    opening = ContainerOpening.objects.create(
        entry=entry, container=container, character=character, result=[]
    )
    assert opening.coins_cp == 0


# ---------------------------------------------------------------------------
# coin_candidates
# ---------------------------------------------------------------------------


def test_candidates_no_step():
    assert coin_candidates(100, 500, None) == (100, 500, 401)


def test_candidates_step_dividing_both_ends():
    assert coin_candidates(100, 500, 100) == (100, 500, 5)


def test_candidates_min_not_multiple_of_step():
    # 110 gp = 11000 cp, step 25 gp = 2500 cp; first multiple above 11000 is 12500 (125 gp).
    assert coin_candidates(11000, 50000, 2500) == (12500, 50000, 16)


def test_candidates_max_rounded_down():
    # 50000 cp, step 3000 -> last multiple <= 50000 is 48000.
    assert coin_candidates(1000, 50000, 3000) == (3000, 48000, 16)


def test_candidates_step_larger_than_range():
    assert coin_candidates(100, 200, 500) == (None, None, 0)


def test_candidates_min_eq_max_with_multiple():
    assert coin_candidates(100, 100, 50) == (100, 100, 1)


def test_candidates_min_eq_max_without_multiple():
    assert coin_candidates(100, 100, 200) == (None, None, 0)


def test_candidates_min_zero():
    assert coin_candidates(0, 100, 25) == (0, 100, 5)


def test_candidates_step_one():
    assert coin_candidates(100, 105, 1) == (100, 105, 6)


# ---------------------------------------------------------------------------
# validate_coin_range
# ---------------------------------------------------------------------------


def test_validate_all_none_passes():
    validate_coin_range(None, None, None)


def test_validate_min_zero_max_ge_one_passes():
    validate_coin_range(0, 100, None)


def test_validate_step_with_no_range_errors_on_round():
    with pytest.raises(ValidationError) as exc:
        validate_coin_range(None, None, 25)
    assert "coins_round_cp" in exc.value.error_dict


def test_validate_only_min_set_errors_on_max():
    with pytest.raises(ValidationError) as exc:
        validate_coin_range(100, None, None)
    assert "coins_max_cp" in exc.value.error_dict


def test_validate_only_max_set_errors_on_min():
    with pytest.raises(ValidationError) as exc:
        validate_coin_range(None, 100, None)
    assert "coins_min_cp" in exc.value.error_dict


def test_validate_negative_min_errors_on_min():
    with pytest.raises(ValidationError) as exc:
        validate_coin_range(-100, 500, None)
    assert "coins_min_cp" in exc.value.error_dict


def test_validate_negative_max_errors_on_max():
    with pytest.raises(ValidationError) as exc:
        validate_coin_range(100, -500, None)
    assert "coins_max_cp" in exc.value.error_dict


def test_validate_max_lt_1_errors_on_max():
    with pytest.raises(ValidationError) as exc:
        validate_coin_range(0, 0, None)
    assert "coins_max_cp" in exc.value.error_dict


def test_validate_max_lt_min_errors_on_max():
    with pytest.raises(ValidationError) as exc:
        validate_coin_range(500, 100, None)
    assert "coins_max_cp" in exc.value.error_dict


def test_validate_step_lt_1_errors_on_round():
    with pytest.raises(ValidationError) as exc:
        validate_coin_range(100, 500, 0)
    assert "coins_round_cp" in exc.value.error_dict


def test_validate_no_multiple_of_step_errors_on_round():
    # Step 500 in range [100, 200] has no multiple.
    with pytest.raises(ValidationError) as exc:
        validate_coin_range(100, 200, 500)
    assert "coins_round_cp" in exc.value.error_dict


def test_validate_collects_all_errors():
    # Multiple problems at once: negative min, max < 1, step with no range.
    with pytest.raises(ValidationError) as exc:
        validate_coin_range(-100, 0, 25)
    error_dict = exc.value.error_dict
    assert "coins_min_cp" in error_dict
    assert "coins_max_cp" in error_dict


# ---------------------------------------------------------------------------
# roll_coins
# ---------------------------------------------------------------------------


class ScriptedRNG:
    """Deterministic rng that records calls and returns pre-defined draws."""

    def __init__(self, draws):
        self.draws = list(draws)
        self.calls = []

    def randint(self, a, b):
        self.calls.append(("randint", a, b))
        return self.draws.pop(0)

    def randrange(self, n):
        self.calls.append(("randrange", n))
        return self.draws.pop(0)


def test_roll_no_step_bounds_over_many_draws():
    seen = set()
    for seed in range(200):
        n = roll_coins(100, 500, None, random.Random(seed))
        assert 100 <= n <= 500
        seen.add(n)
    assert len(seen) > 1


def test_roll_fixed_amount_draws_nothing():
    rng = ScriptedRNG([])
    assert roll_coins(100, 100, None, rng) == 100
    assert rng.calls == []


def test_roll_with_step_one_candidate_draws_nothing():
    rng = ScriptedRNG([])
    assert roll_coins(100, 100, 25, rng) == 100
    assert rng.calls == []


def test_roll_with_step_uses_formula():
    # Range [110, 500], step 25: first=125, last=500, count=(500-125)//25+1=16.
    # Draw 0 -> 125, draw 15 -> 500.
    rng = ScriptedRNG([0])
    assert roll_coins(110, 500, 25, rng) == 125
    assert rng.calls == [("randrange", 16)]

    rng = ScriptedRNG([15])
    assert roll_coins(110, 500, 25, rng) == 500


def test_roll_with_step_all_results_in_candidates():
    seen = set()
    for seed in range(500):
        n = roll_coins(110, 500, 25, random.Random(seed))
        # Must be a multiple of 25 in [125, 500].
        assert n % 25 == 0
        assert 125 <= n <= 500
        seen.add(n)
    assert len(seen) == 16


def test_roll_value_error_on_no_candidates():
    with pytest.raises(ValueError):
        roll_coins(100, 200, 500, random.Random(1))


# ---------------------------------------------------------------------------
# format_coin_range
# ---------------------------------------------------------------------------


def test_format_no_range(club):
    item = _item(club, coins_min_cp=None, coins_max_cp=None)
    assert format_coin_range(item) == ""


def test_format_min_eq_max(club):
    item = _item(club, coins_min_cp=500, coins_max_cp=500)
    assert format_coin_range(item) == "5 gp"


def test_format_range(club):
    item = _item(club, coins_min_cp=500, coins_max_cp=5000)
    assert format_coin_range(item) == "5 gp to 50 gp"


def test_format_with_step(club):
    item = _item(club, coins_min_cp=500, coins_max_cp=5000, coins_round_cp=2500)
    assert format_coin_range(item) == "5 gp to 50 gp, rounded to 25 gp"


def test_format_min_zero(club):
    item = _item(club, coins_min_cp=0, coins_max_cp=100)
    assert format_coin_range(item) == "0 cp to 1 gp"


def test_format_takes_plain_object():
    from types import SimpleNamespace

    obj = SimpleNamespace(coins_min_cp=500, coins_max_cp=5000, coins_round_cp=None)
    assert format_coin_range(obj) == "5 gp to 50 gp"


# ---------------------------------------------------------------------------
# is_coin_bag
# ---------------------------------------------------------------------------


def test_is_coin_bag_container_with_range(club):
    item = _item(club, coins_min_cp=500, coins_max_cp=5000)
    assert item.is_coin_bag is True


def test_is_coin_bag_container_without_range(club):
    item = _item(club, coins_min_cp=None, coins_max_cp=None)
    assert item.is_coin_bag is False


def test_is_coin_bag_non_container_with_range(club):
    item = Item.objects.create(
        club=club, name="Not a container", coins_min_cp=500, coins_max_cp=5000
    )
    assert item.is_coin_bag is False


# ---------------------------------------------------------------------------
# validate_container_config with coin range
# ---------------------------------------------------------------------------


def test_validate_coin_bag_no_slots_passes(club):
    """A coin bag with no slots but a coin range passes validation."""
    bag = make_coin_bag(club, min_cp=500, max_cp=5000)
    validate_container_config(bag)  # does not raise


def test_validate_neither_slots_nor_range_fails(club):
    """A container with neither slots nor a coin range still fails."""
    container = make_container(club)
    with pytest.raises(ValidationError):
        validate_container_config(container)


def test_validate_invalid_range_fails(club):
    """A container with an invalid coin range fails validation."""
    bag = make_coin_bag(club, min_cp=500, max_cp=5000)
    bag.coins_max_cp = 100  # max < min
    with pytest.raises(ValidationError) as exc:
        validate_container_config(bag)
    assert "coins_max_cp" in str(exc.value)
