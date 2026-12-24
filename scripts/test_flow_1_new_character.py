"""Browser-free tests for the pure helpers in scripts/flow_checks/flow_1_new_character.py."""

import pytest

from scripts.flow_checks.flow_1_new_character import (
    first_int,
    parse_coins,
    parse_header_line,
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


def test_parse_header_line_splits_on_dots():
    assert parse_header_line("Level 1 · Cleric · Human · Acolyte · She/her · Neutral good") == [
        "Level 1",
        "Cleric",
        "Human",
        "Acolyte",
        "She/her",
        "Neutral good",
    ]


def test_parse_header_line_empty():
    assert parse_header_line("") == [""]


@pytest.mark.story("U986")
def test_coin_reader_ignores_full_unit_name():
    from scripts.flow_checks.flow_1_new_character import parse_coins, short_units

    for text in ("60 gpgold pieces", "60 gp\ngold pieces", "60 gp"):
        assert parse_coins([text]) == 6000
    assert short_units("2000 cpcopper pieces") == "2000 cp"


@pytest.mark.story("U812")
def test_parse_step_strip_reads_number_total_and_name():
    from scripts.flow_checks.flow_1_new_character import parse_step_strip

    assert parse_step_strip("Test\nStep 3 of 9: Starting gear\nAll steps") == (
        3,
        9,
        "Starting gear",
    )
    assert parse_step_strip("Step 6 of 9: Features and feats") == (6, 9, "Features and feats")
    assert parse_step_strip("no strip here") is None
    assert parse_step_strip(None) is None


@pytest.mark.story("U812")
def test_parse_hub_status_pairs_each_step_with_its_badge():
    from scripts.flow_checks.flow_1_new_character import parse_hub_status

    text = "Set up Test Cleric\nName\nDone\nStarting gear\nDone\nSpells\nTo do\nAbout\nOptional\n"
    assert parse_hub_status(text) == {
        "Name": "Done",
        "Starting gear": "Done",
        "Spells": "To do",
        "About": "Optional",
    }
    assert parse_hub_status("") == {}


@pytest.mark.story("U986")
def test_parse_reveal_item_reads_name_and_quantity():
    from scripts.flow_checks.flow_1_new_character import parse_reveal_item

    assert parse_reveal_item("📜\nParchment (one sheet)\nx10") == ("Parchment (one sheet)", 10)
    assert parse_reveal_item("🛡️\nShield") == ("Shield", 1)
    assert parse_reveal_item("✝️\nAmulet (Holy Symbol)\nx2") == ("Amulet (Holy Symbol)", 2)
    assert parse_reveal_item("") is None


@pytest.mark.story("U1063")
def test_parse_summary_picks_groups_picks_under_their_choice():
    from scripts.flow_checks.flow_1_new_character import parse_summary_picks

    text = (
        "Your choices\nTest Cleric\nStep 6 of 9: Features and feats\nAll steps\n"
        "Core Cleric Traits\nHistory\nUndo\nMedicine\nUndo\n"
        "Divine Order\nThaumaturge\nUndo\n"
        "Still open\nSkillful\nVersatile\nSee all choices\n"
    )
    assert parse_summary_picks(text) == {
        "Core Cleric Traits": ["History", "Medicine"],
        "Divine Order": ["Thaumaturge"],
    }
    assert parse_summary_picks("Still open\nSkillful") == {}
