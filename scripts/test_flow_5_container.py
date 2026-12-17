"""Browser-free tests for the pure helpers in scripts/flow_checks/flow_5_container.py."""

from scripts.flow_checks.flow_5_container import (
    ENCHANTED_LABEL,
    PACK_CONTENTS,
    below_and_on_screen,
    expected_reveal_labels,
    inventory_delta,
    parse_reveal_row,
    seed_snippet_compiles,
)


def test_parse_reveal_row_parses_quantity_and_name():
    assert parse_reveal_row("+10 Torch") == (10, "Torch")
    assert parse_reveal_row("+1 Hempen rope (50 ft)") == (1, "Hempen rope (50 ft)")
    assert parse_reveal_row("+1 Bedroll") == (1, "Bedroll")
    assert parse_reveal_row("  +5 Ration  ") == (5, "Ration")


def test_parse_reveal_row_rejects_unreadable_text():
    assert parse_reveal_row("") is None
    assert parse_reveal_row("Torch") is None
    assert parse_reveal_row("+0 Torch") == (0, "Torch")
    assert parse_reveal_row("+abc Torch") is None


def test_expected_reveal_labels_matches_pack_contents():
    assert expected_reveal_labels() == [f"+{qty} {name}" for name, qty in PACK_CONTENTS]
    assert len(expected_reveal_labels()) == 8


def test_inventory_delta_reports_changed_items_only():
    before = {"Explorer's Pack": 5, "Torch": 5, "Backpack": 0}
    after = {"Explorer's Pack": 4, "Torch": 15, "Backpack": 1, "Bedroll": 1}
    delta = inventory_delta(before, after)
    assert delta == {
        "Explorer's Pack": (-1, 5, 4),
        "Torch": (10, 5, 15),
        "Backpack": (1, 0, 1),
        "Bedroll": (1, 0, 1),
    }


def test_inventory_delta_empty_when_unchanged():
    before = {"Rope": 1, "Torch": 5}
    assert inventory_delta(before, dict(before)) == {}


def test_seed_snippet_compiles():
    assert seed_snippet_compiles()


def test_below_and_on_screen_checks_icon_and_width():
    icon = {"x": 100, "y": 50, "width": 80, "height": 80}
    ok = {"x": 10, "y": 140, "width": 100, "height": 20}
    assert below_and_on_screen(ok, icon, 390)
    assert not below_and_on_screen({**ok, "y": 60}, icon, 390)
    assert not below_and_on_screen({**ok, "x": 350}, icon, 390)


def test_enchanted_label_parses():
    assert parse_reveal_row(ENCHANTED_LABEL) == (1, "Longsword +1")
