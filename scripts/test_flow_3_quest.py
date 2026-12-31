"""Browser-free tests for the pure helpers in scripts/flow_checks/flow_3_quest.py."""

import pytest

from scripts.flow_checks.flow_3_quest import (
    coin_texts_equal,
    fanfare_title,
    notice_have_text,
    parse_inv_qty,
)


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
        notice_have_text(10, 10, 25, "sheet", short=False) == "10 of 10 sheets (you have 25) Enough"
    )
    assert notice_have_text(1, 1, 1, "sheet", short=False) == "1 of 1 sheet Enough"
    # Short rows (have < need) show the cap and no "Enough".
    assert notice_have_text(3, 99, 3, "", short=True) == "3 of 99"
    assert notice_have_text(0, 5, 0, "", short=True) == "0 of 5"


def test_fanfare_title_single_and_multi():
    assert fanfare_title(["Pelts for the Tanner"]) == "Quest complete: Pelts for the Tanner"
    assert (
        fanfare_title(["Maps for the Cartographer", "Torches for the Watch"]) == "2 quests complete"
    )


@pytest.mark.story("U986")
def test_coin_reader_ignores_full_unit_name():
    from scripts.flow_checks.flow_3_quest import coin_texts_equal

    assert coin_texts_equal("60 gpgold pieces", "6,000 cpcopper pieces")
    assert not coin_texts_equal("60 gpgold pieces", "5 gpgold pieces")


@pytest.mark.story("U131")
def test_parse_inv_qty_reads_owned_units():
    assert parse_inv_qty("5 sheets") == 5
    assert parse_inv_qty("×2 (1 available)") == 2
    assert parse_inv_qty("3 of 10 sheets") == 10
    assert parse_inv_qty(None) is None
