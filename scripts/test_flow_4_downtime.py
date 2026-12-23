"""Browser-free tests for the pure helpers in scripts/flow_checks/flow_4_downtime.py."""

import pytest

from scripts.flow_checks.flow_4_downtime import (
    COST_HIGH,
    FORCE_CLOSE_ROLL,
    SEED_EXTRAS,
    dt_points,
    first_int,
    normalize,
    parse_result_pk,
    reward_delta,
    wait_until,
)


def test_dt_points_reads_balance_lines():
    assert dt_points("Aria Windrunner has 2 downtime points.") == 2
    assert dt_points("Aria Windrunner has 1 downtime point.") == 1
    assert dt_points("Aria Windrunner has 0 downtime points.") == 0
    assert dt_points("now has 1 downtime point.") == 1
    assert dt_points("no points here") is None
    assert dt_points(None) is None


def test_first_int_reads_quantity_not_substrings():
    assert first_int("× 3") == 3
    assert first_int("25 sheet") == 25
    assert first_int("× 10") == 10
    assert first_int(None) is None
    assert first_int("none") is None


def test_parse_result_pk_reads_replay_href():
    assert parse_result_pk("/c/demo/downtime/result/7/replay/") == "7"
    assert parse_result_pk("/c/demo/downtime/result/7/replay") == "7"
    assert parse_result_pk("/c/demo/downtime/result/42/replay/") == "42"
    assert parse_result_pk("/c/demo/downtime/play/") is None
    assert parse_result_pk(None) is None
    assert parse_result_pk("") is None


def test_wait_until_returns_value_or_none():
    assert wait_until(lambda: "ok", timeout=1) == "ok"
    assert wait_until(lambda: False, timeout=0.2, interval=0.05) is None


def test_seed_extras_is_valid_python():
    compile(SEED_EXTRAS, "<seed_extras>", "exec")
    assert "Work at a bakery" not in SEED_EXTRAS
    assert f'name="{COST_HIGH}", cost=9' in SEED_EXTRAS
    assert "Future dig" in SEED_EXTRAS


@pytest.mark.story("D11")
def test_normalize_reward_table_and_result_spacing():
    assert normalize("20 sp,\n   2 x Sweet roll") == "20 sp, 2 x Sweet roll"


@pytest.mark.story("D11")
def test_reward_delta_reads_coins_items_and_no_reward():
    assert reward_delta("1 gp 5 sp, 2 x Sweet roll") == (150, {"Sweet roll": 2})
    assert reward_delta("1 x Loaf of bread") == (0, {"Loaf of bread": 1})
    assert reward_delta("Nothing") == (0, {})


@pytest.mark.story("D11")
def test_forced_roll_snippet_is_valid_python():
    compile(FORCE_CLOSE_ROLL.replace("__PK__", "1"), "<force_close_roll>", "exec")


@pytest.mark.story("U986")
def test_coin_reader_ignores_full_unit_name():
    from scripts.flow_checks.flow_4_downtime import parse_coins, reward_delta

    for text in ("60 gpgold pieces", "60 gp\ngold pieces", "60 gp"):
        assert parse_coins([text]) == 6000
    expected = reward_delta("1 gp 5 sp, 2 x Sweet roll")
    assert expected[0] == 150
    assert reward_delta("1 gpgold pieces 5 spsilver pieces, 2 x Sweet roll") == expected
