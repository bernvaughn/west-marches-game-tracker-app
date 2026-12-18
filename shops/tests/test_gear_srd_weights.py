"""General Store gear weights match the SRD (U154)."""

import pytest

from shops.gear import GENERAL_STORE_GEAR

SRD_WEIGHTS = {
    "Waterskin": 5,
    "Manacles": 6,
    "Pole": 7,
    "Pot, Iron": 10,
    "Ram, Portable": 35,
    "Lantern, Bullseye": 2,
    "Barrel": 70,
    "Bottle, Glass": 2,
    "Bucket": 2,
    "Case, Crossbow Bolt": 1,
    "Flask": 1,
    "Hunting Trap": 25,
    "Jug": 4,
    "Net": 3,
    "Crystal (Arcane Focus)": 1,
    "Orb (Arcane Focus)": 3,
    "Rod (Arcane Focus)": 2,
    "Staff (Arcane Focus)": 4,
    "Wand (Arcane Focus)": 1,
    "Staff (Druidic Focus)": 4,
    "Yew Wand (Druidic Focus)": 1,
}


@pytest.mark.story("U154")
def test_gear_has_srd_weights():
    by_name = {g.name: g for g in GENERAL_STORE_GEAR}
    for name, weight in SRD_WEIGHTS.items():
        assert by_name[name].weight_lb == weight, name


@pytest.mark.story("U154")
def test_emblem_has_no_weight():
    by_name = {g.name: g for g in GENERAL_STORE_GEAR}
    assert by_name["Emblem (Holy Symbol)"].weight_lb is None
