"""Browser-free tests for the pure helpers in scripts/flow_checks/flow_2_shop_buy.py."""

from scripts.flow_checks.flow_2_shop_buy import (
    first_int,
    parse_coins,
    parse_coins_text,
    parse_qty,
    pick_buy_target,
)


def test_parse_coins_sums_units_to_copper():
    assert parse_coins(["60 gp"]) == 6000
    assert parse_coins(["1 pp", "2 gp", "5 sp", "3 cp"]) == 1000 + 200 + 50 + 3
    assert parse_coins(["1,250 gp"]) == 125000


def test_parse_coins_rejects_unreadable_text():
    assert parse_coins([]) is None
    assert parse_coins(["lots"]) is None


def test_parse_coins_text_handles_single_string():
    assert parse_coins_text("50 gp") == 5000
    assert parse_coins_text("49 gp 9 sp") == 4900 + 90
    assert parse_coins_text("1 pp 2 gp 5 sp 3 cp") == 1000 + 200 + 50 + 3
    assert parse_coins_text("") is None
    assert parse_coins_text("no coins here") is None


def test_first_int_reads_quantity_not_substrings():
    assert first_int("× 3") == 3
    assert first_int("25 sheet") == 25
    assert first_int("× 10") == 10
    assert first_int(None) is None
    assert first_int("none") is None


def test_parse_qty_treats_unlimited_as_none():
    assert parse_qty("Unlimited") is None
    assert parse_qty("") is None
    assert parse_qty("4") == 4
    assert parse_qty("  2  ") == 2


def test_pick_buy_target_prefers_limited_stock():
    rows = [
        {"item": "Sack", "price_cp": 1, "is_limited": False, "has_buy": True},
        {"item": "Rope", "price_cp": 100, "is_limited": True, "has_buy": True},
        {"item": "Torch", "price_cp": 1, "is_limited": True, "has_buy": True},
    ]
    target = pick_buy_target(rows, 5000)
    # Cheapest limited item (Torch 1cp) wins over Sack (1cp unlimited) and Rope.
    assert target == {"item": "Torch", "price_cp": 1, "is_limited": True, "has_buy": True}


def test_pick_buy_target_falls_back_to_unlimited():
    rows = [
        {"item": "Sack", "price_cp": 1, "is_limited": False, "has_buy": True},
        {"item": "Rope", "price_cp": 100, "is_limited": False, "has_buy": True},
    ]
    target = pick_buy_target(rows, 5000)
    assert target == {"item": "Sack", "price_cp": 1, "is_limited": False, "has_buy": True}


def test_pick_buy_target_skips_unaffordable():
    rows = [
        {"item": "Sack", "price_cp": 1, "is_limited": False, "has_buy": True},
        {"item": "Spyglass", "price_cp": 100000, "is_limited": False, "has_buy": True},
    ]
    target = pick_buy_target(rows, 50)
    assert target == {"item": "Sack", "price_cp": 1, "is_limited": False, "has_buy": True}


def test_pick_buy_target_returns_none_when_nothing_affordable():
    rows = [
        {"item": "Spyglass", "price_cp": 100000, "is_limited": False, "has_buy": True},
    ]
    assert pick_buy_target(rows, 50) is None
    assert pick_buy_target([], 5000) is None
    assert pick_buy_target(rows, None) is None


# New tests for junk total parsing (simulating the read_junk_total logic)
def test_junk_total_parsing():
    """Test the regex logic used in read_junk_total (first match only)."""
    import re

    CP_PER = {"cp": 1, "sp": 10, "gp": 100, "pp": 1000}

    def parse_junk_total(text: str) -> int | None:
        match = re.search(r"([\d,]+)\s*(pp|gp|sp|cp)", text)
        if not match:
            return None
        return int(match.group(1).replace(",", "")) * CP_PER[match.group(2)]

    assert parse_junk_total("Total for ticked rows: 5 sp") == 50
    # read_junk_total uses re.search (first match only), so "1 gp 5 sp" returns 100 (1 gp)
    assert parse_junk_total("Total for ticked rows: 1 gp 5 sp") == 100
    assert parse_junk_total("Total for ticked rows: 100 cp") == 100
    assert parse_junk_total("Total for ticked rows: 2 pp") == 2000
    assert parse_junk_total("No total here") is None
    assert parse_junk_total("") is None


# Test for parsing coin delta from history lines
def test_history_coin_delta_parsing():
    """Test parsing coin deltas from history entry lines."""
    # The history lines contain things like "+5 sp" or "-1 gp"
    import re

    def parse_delta(text: str) -> int | None:
        match = re.search(r"([+-])([\d,]+)\s*(pp|gp|sp|cp)", text)
        if not match:
            return None
        sign = 1 if match.group(1) == "+" else -1
        return (
            sign
            * int(match.group(2).replace(",", ""))
            * {"cp": 1, "sp": 10, "gp": 100, "pp": 1000}[match.group(3)]
        )

    assert parse_delta("+5 sp") == 50
    assert parse_delta("-1 gp") == -100
    assert parse_delta("+2 pp") == 2000
    assert parse_delta("-10 cp") == -10
    assert parse_delta("no coins") is None
