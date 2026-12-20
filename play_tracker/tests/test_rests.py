"""Pure tests for the rest functions."""

import pytest

from play_tracker import rests
from play_tracker import state as state_mod
from play_tracker.tracker import Box, Tracker


def _box(key, count, recharge, kind="feature_use"):
    return {
        "key": key,
        "kind": kind,
        "label": key,
        "count": count,
        "recharge": recharge,
        "group": "x",
    }


def _snap(boxes, edition="2024", max_hp=30):
    return {"edition": edition, "max_hp": max_hp, "boxes": boxes}


def _state(spent, hp=10):
    return {"hp": hp, "temp_hp": 4, "death": {"success": 1, "fail": 2}, "spent": dict(spent)}


MIXED = [
    _box("hd-d8", 5, "hit_dice", "hit_dice"),
    _box("slot-1", 2, "long", "spell_slot"),
    _box("pact", 2, "short", "pact_slot"),
    _box("f-short", 1, "short"),
    _box("f-sol", 1, "short_or_long"),
    _box("f-long", 1, "long"),
    _box("f-dawn", 1, "dawn"),
    _box("f-none", 1, ""),
]
ALL_SPENT = {b["key"]: b["count"] for b in MIXED}


@pytest.mark.story("U766")
def test_short_rest_restores_short_boxes_and_spends_dice():
    out = rests.short_rest(_state(ALL_SPENT), _snap(MIXED), dice={"hd-d8": 9}, hp_gained=7)
    assert set(out["spent"]) == {"hd-d8", "slot-1", "f-long", "f-dawn", "f-none"}
    assert out["spent"]["hd-d8"] == 5
    assert out["hp"] == 17


@pytest.mark.story("U766")
def test_short_rest_spends_dice_on_top_of_spent_and_clamps_hp():
    snap = _snap(MIXED)
    out = rests.short_rest(_state({"hd-d8": 2}, hp=28), snap, dice={"hd-d8": 2}, hp_gained=9)
    assert out["spent"]["hd-d8"] == 4
    assert state_mod.clean(out, snap)["hp"] == 30


@pytest.mark.story("U766")
def test_short_rest_hp_has_no_cap_without_max():
    out = rests.short_rest(_state({}, hp=5), _snap(MIXED, max_hp=None), hp_gained=7)
    assert state_mod.clean(out, _snap(MIXED, max_hp=None))["hp"] == 12


@pytest.mark.story("U766")
def test_long_rest_2024_restores_everything_but_dawn_and_none():
    out = rests.long_rest(_state(ALL_SPENT), _snap(MIXED))
    assert set(out["spent"]) == {"f-dawn", "f-none"}
    assert out["hp"] == 30 and out["temp_hp"] == 0
    assert out["death"] == {"success": 0, "fail": 0}


@pytest.mark.story("U766")
@pytest.mark.parametrize(("total", "back"), [(5, 2), (1, 1), (4, 2)])
def test_long_rest_2014_gives_back_half_at_least_one(total, back):
    snap = _snap([_box("hd-d8", total, "hit_dice", "hit_dice")], edition="2014")
    out = rests.long_rest(_state({"hd-d8": total}), snap)
    assert out["spent"].get("hd-d8", 0) == total - back


@pytest.mark.story("U766")
def test_long_rest_2014_multiclass_gives_largest_die_first():
    boxes = [_box("hd-d6", 3, "hit_dice", "hit_dice"), _box("hd-d10", 2, "hit_dice", "hit_dice")]
    snap = _snap(boxes, edition="2014")
    out = rests.long_rest(_state({"hd-d6": 3, "hd-d10": 2}), snap)
    assert out["spent"] == {"hd-d6": 3}
    out = rests.long_rest(_state({"hd-d6": 3, "hd-d10": 1}), snap)
    assert out["spent"] == {"hd-d6": 2}


@pytest.mark.story("U766")
def test_new_day_restores_only_dawn():
    out = rests.new_day(_state(ALL_SPENT), _snap(MIXED))
    assert set(ALL_SPENT) - set(out["spent"]) == {"f-dawn"}


@pytest.mark.story("U766")
def test_menu_has_dawn():
    def tracker(boxes):
        return Tracker(header={}, reference={}, max_hp=1, boxes=tuple(Box(**b) for b in boxes))

    assert rests.menu(tracker(MIXED), {})["has_dawn"] is True
    assert rests.menu(tracker(MIXED[:3]), {})["has_dawn"] is False
    assert [r["key"] for r in rests.menu(tracker(MIXED[:3]), {})["rests"]] == ["short", "long"]
    assert rests.menu(tracker(MIXED), {"spent": {"hd-d8": 2}})["hit_dice"][0][1] == 3


@pytest.mark.story("U796")
def test_rests_restore_short_one_boxes():
    snap = _snap([*MIXED, _box("f-pool", 3, "short_one"), _box("f-unused", 3, "short_one")])
    state = _state({**ALL_SPENT, "f-pool": 2})
    once = rests.short_rest(state, snap)
    assert once["spent"] == {
        "hd-d8": 5,
        "slot-1": 2,
        "f-long": 1,
        "f-dawn": 1,
        "f-none": 1,
        "f-pool": 1,
    }
    assert "f-pool" not in rests.short_rest(once, snap)["spent"]
    assert rests.long_rest(state, snap)["spent"] == {"f-dawn": 1, "f-none": 1}
