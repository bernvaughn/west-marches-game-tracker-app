"""Tests for the plain-text helpers for a feature's numbers."""

from types import SimpleNamespace

import pytest

from character_options import feature_numbers as fn

TABLE = {
    "columns": ["Energy dice"],
    "rows": [
        {"level": 3, "values": ["4d6"]},
        {"level": 5, "values": ["6d8"]},
    ],
}
WIDE = {
    "columns": ["Energy dice", "Die"],
    "rows": [
        {"level": 3, "values": ["4d6", "d6"]},
        {"level": 5, "values": ["6d8", ""]},
    ],
}


def feature(**kw):
    base = {"uses_kind": "", "uses_count": 0, "uses_ability": "", "recharge": ""}
    return SimpleNamespace(**{**base, **kw})


@pytest.mark.story("U449")
def test_recharge_labels():
    assert [fn.recharge_label(k) for k in ("short", "long", "short_or_long", "dawn", "")] == [
        "short rest",
        "long rest",
        "short or long rest",
        "dawn",
        "",
    ]


@pytest.mark.story("U449")
def test_uses_value():
    assert fn.uses_value(feature(uses_kind="fixed", uses_count=3), 2, {}) == 3
    assert fn.uses_value(feature(uses_kind="proficiency"), 4, {}) == 4
    wis = feature(uses_kind="ability", uses_ability="wisdom")
    assert fn.uses_value(wis, 2, {"wisdom": 16}) == 3
    assert fn.uses_value(wis, 2, {"wisdom": 8}) == 1
    assert fn.uses_value(wis, 2, {"wisdom": None}) is None
    assert fn.uses_value(feature(), 2, {}) is None


@pytest.mark.story("U449")
def test_uses_line():
    assert fn.uses_line(feature(uses_kind="fixed", uses_count=3, recharge="long"), 2, {}) == (
        "3 uses, long rest"
    )
    assert fn.uses_line(feature(uses_kind="fixed", uses_count=1, recharge="dawn"), 2, {}) == (
        "1 use, dawn"
    )
    assert fn.uses_line(feature(uses_kind="fixed", uses_count=3), 2, {}) == "3 uses"
    assert fn.uses_line(feature(recharge="long"), 2, {}) == "Long rest"
    assert fn.uses_line(feature(), 2, {}) == ""
    wis = feature(uses_kind="ability", uses_ability="wisdom")
    assert fn.uses_line(wis, 2, {"wisdom": None}) == "Uses: Wisdom modifier (at least 1)"
    wis_long = feature(uses_kind="ability", uses_ability="wisdom", recharge="long")
    assert fn.uses_line(wis_long, 2, {"wisdom": None}) == (
        "Uses: Wisdom modifier (at least 1), long rest"
    )
    assert fn.uses_line(wis_long, 2, {"wisdom": 18}) == "4 uses, long rest"


@pytest.mark.story("U449")
def test_uses_summary():
    assert fn.uses_summary(feature(uses_kind="fixed", uses_count=3)) == "3 uses"
    assert fn.uses_summary(feature(uses_kind="fixed", uses_count=1)) == "1 use"
    assert fn.uses_summary(feature(uses_kind="proficiency")) == "Proficiency bonus uses"
    wis = feature(uses_kind="ability", uses_ability="wisdom", recharge="long")
    assert fn.uses_summary(wis) == "Wisdom modifier uses (at least 1), long rest"
    assert fn.uses_summary(feature(recharge="long")) == "Long rest"
    assert fn.uses_summary(feature()) == ""


@pytest.mark.story("U450")
def test_level_row():
    assert fn.level_row({}, 5) is None
    assert fn.level_row(TABLE, 2) is None
    assert fn.level_row(TABLE, 3)["values"] == ["4d6"]
    assert fn.level_row(TABLE, 4)["values"] == ["4d6"]
    assert fn.level_row(TABLE, 20)["values"] == ["6d8"]


@pytest.mark.story("U450")
def test_level_row_text():
    assert fn.level_row_text(TABLE, fn.level_row(TABLE, 5)) == "Energy dice: 6d8"
    assert fn.level_row_text(WIDE, fn.level_row(WIDE, 3)) == "Energy dice: 4d6 · Die: d6"
    assert fn.level_row_text(WIDE, fn.level_row(WIDE, 5)) == "Energy dice: 6d8 · Die: —"
    assert fn.level_row_text(TABLE, None) == ""


@pytest.mark.story("U452")
def test_table_summary():
    assert fn.table_summary(TABLE) == "Energy dice: 4d6 at level 3, 6d8 at level 5"
    assert fn.table_summary(WIDE) == (
        "Level 3: Energy dice 4d6, Die d6; Level 5: Energy dice 6d8, Die —"
    )
    assert fn.table_summary({}) == ""


@pytest.mark.story("U793")
@pytest.mark.parametrize(
    ("cost", "phrase"),
    [
        ({"kind": "spell_slot", "min_level": 1}, "spend a spell slot"),
        ({"kind": "spell_slot", "min_level": 2}, "spend a level 2+ spell slot"),
        ({"kind": "pact_slot"}, "spend a Pact Magic slot"),
    ],
)
def test_restore_cost_in_use_text(cost, phrase):
    f = feature(uses_kind="fixed", uses_count=1, recharge="short_or_long", restore_with=cost)
    expected = f"1 use, short or long rest; or {phrase}"
    assert fn.uses_line(f, None, None) == expected
    assert fn.uses_summary(f) == expected


POOL = {
    "columns": ["Points"],
    "rows": [
        {"level": 2, "values": ["2"]},
        {"level": 5, "values": ["5"]},
        {"level": 20, "values": ["Unlimited"]},
    ],
}


@pytest.mark.story("U795")
def test_table_uses_line_reads_the_level_row():
    f = feature(uses_kind="table", recharge="long", level_table=POOL, resource="sorcery_points")
    assert fn.uses_line(f, 3, None, level=6) == "5 uses (Sorcery Points), long rest"
    assert fn.uses_value(f, 3, None, level=6) == 5


@pytest.mark.story("U795")
def test_table_uses_unlimited_and_missing_rows():
    f = feature(uses_kind="table", recharge="long", level_table=POOL, resource="rage")
    assert fn.uses_line(f, 3, None, level=20) == "Unlimited uses (Rage), long rest"
    assert fn.uses_value(f, 3, None, level=20) is None
    below = "Uses from the level table (Rage), long rest"
    assert fn.uses_line(f, 3, None, level=1) == below
    assert fn.uses_line(f, 3, None) == below


@pytest.mark.story("U795")
def test_table_uses_summary_and_pool_on_other_kinds():
    f = feature(uses_kind="table", recharge="long", level_table=POOL, resource="rage")
    assert fn.uses_summary(f) == "Uses from the level table (Rage), long rest"
    fixed = feature(uses_kind="fixed", uses_count=2, recharge="short", resource="wild_shape")
    assert fn.uses_line(fixed, 2, None) == "2 uses (Wild Shape), short rest"


@pytest.mark.story("U796")
@pytest.mark.parametrize(
    ("resource", "amount", "price"),
    [
        ("sorcery_points", 5, "5 Sorcery Points"),
        ("sorcery_points", 1, "1 Sorcery Point"),
        ("focus_points", 1, "1 Focus Point"),
        ("psionic_energy_dice", 1, "1 Psionic Energy Die"),
        ("psionic_energy_dice", 3, "3 Psionic Energy Dice"),
        ("channel_divinity", 2, "2 uses of Channel Divinity"),
        ("rage", 1, "1 use of Rage"),
    ],
)
def test_resource_restore_cost_in_use_text(resource, amount, price):
    cost = {"kind": "resource", "resource": resource, "amount": amount}
    f = feature(uses_kind="fixed", uses_count=1, recharge="long", restore_with=cost)
    expected = f"1 use, long rest; or spend {price}"
    assert fn.uses_line(f, None, None) == expected
    assert fn.uses_summary(f) == expected


@pytest.mark.story("U797")
def test_short_one_recharge_label_and_uses_line():
    recharge = "one on a short rest, all on a long rest"
    assert fn.recharge_label("short_one") == recharge
    pool = feature(
        uses_kind="fixed", uses_count=2, recharge="short_one", resource="channel_divinity"
    )
    assert fn.uses_line(pool, 2, {}) == f"2 uses (Channel Divinity), {recharge}"
