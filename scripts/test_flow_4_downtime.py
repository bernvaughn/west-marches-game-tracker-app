"""Browser-free tests for the pure helpers in scripts/flow_checks/flow_4_downtime.py."""

from scripts.flow_checks.flow_4_downtime import (
    SEED_EXTRAS,
    dt_points,
    first_int,
    parse_result_pk,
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
    assert "Copy a manuscript" in SEED_EXTRAS
    assert "Future dig" in SEED_EXTRAS
