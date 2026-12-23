"""Browser-free tests for the pure helpers in scripts/flow_checks/flow_3_quest.py."""

import pytest

from scripts.flow_checks.flow_3_quest import (
    coin_texts_equal,
    fanfare_title,
    first_int,
    notice_have_text,
    parse_coins,
    wait_until,
)


def test_parse_coins_sums_units_to_copper():
    assert parse_coins(["60 gp"]) == 6000
    assert parse_coins(["1 pp", "2 gp", "5 sp", "3 cp"]) == 1000 + 200 + 50 + 3
    assert parse_coins(["1,250 gp"]) == 125000


def test_parse_coins_rejects_unreadable_text():
    assert parse_coins([]) is None
    assert parse_coins(["lots"]) is None


def test_first_int_reads_quantity_not_substrings():
    assert first_int("× 3") == 3
    assert first_int("25 sheet") == 25
    assert first_int("× 10") == 10
    assert first_int(None) is None
    assert first_int("none") is None


def test_wait_until_returns_value_or_none():
    assert wait_until(lambda: "ok", timeout=1) == "ok"
    assert wait_until(lambda: False, timeout=0.2, interval=0.05) is None


def test_coin_texts_equal_same_amount_different_units():
    assert coin_texts_equal("5 gp", "500 cp") is True
    assert coin_texts_equal("10 gp", "1000 cp") is True
    assert coin_texts_equal("1 pp", "1000 cp") is True


def test_coin_texts_equal_rejects_mismatched_amounts():
    assert coin_texts_equal("5 gp", "50 gp") is False
    assert coin_texts_equal("5 gp", "5000 cp") is False


def test_coin_texts_equal_handles_none():
    assert coin_texts_equal(None, None) is True
    assert coin_texts_equal("5 gp", None) is False
    assert coin_texts_equal(None, "500 cp") is False


def test_notice_have_text_mirrors_the_board_row():
    # Capped at the need, with the real holding shown when it exceeds the need.
    assert notice_have_text(3, 3, 3, "", short=False) == "3 of 3 Enough"
    assert (
        notice_have_text(10, 10, 25, "sheet", short=False) == "10 of 10 sheet (you have 25) Enough"
    )
    # Short rows (have < need) show the cap and no "Enough".
    assert notice_have_text(3, 99, 3, "", short=True) == "3 of 99"
    assert notice_have_text(0, 5, 0, "", short=True) == "0 of 5"


def test_fanfare_title_single_and_multi():
    assert fanfare_title(["Pelts for the Tanner"]) == "Quest complete: Pelts for the Tanner"
    assert (
        fanfare_title(["Maps for the Cartographer", "Torches for the Watch"])
        == "Quests complete: Maps for the Cartographer, Torches for the Watch"
    )


@pytest.mark.story("U986")
def test_coin_reader_ignores_full_unit_name():
    from scripts.flow_checks.flow_3_quest import coin_texts_equal, parse_coins

    for text in ("60 gpgold pieces", "60 gp\ngold pieces", "60 gp"):
        assert parse_coins([text]) == 6000
    assert coin_texts_equal("60 gpgold pieces", "6,000 cpcopper pieces")
    assert not coin_texts_equal("60 gpgold pieces", "5 gpgold pieces")
