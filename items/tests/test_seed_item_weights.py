"""The seed_item_weights catch-up command (story U154 seeding)."""

from io import StringIO

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from accounts.club_seeding import seed_new_club
from items.models import Item
from shops.gear import GENERAL_STORE_GEAR
from starting_equipment.seeding import STARTING_EQUIPMENT_WEIGHTS

pytestmark = [pytest.mark.django_db]


def run(club, apply=False, all_clubs=False):
    out = StringIO()
    args = ["seed_item_weights"]
    if all_clubs:
        args.append("--all")
    else:
        args += ["--club", club.slug]
    if apply:
        args.append("--apply")
    call_command(*args, stdout=out)
    return out.getvalue()


def weights(club):
    """{name: weight_hundredth_lb} for every item in the club."""
    return {
        row["name"]: row["weight_hundredth_lb"]
        for row in Item.objects.filter(club=club)
        .order_by("name")
        .values("name", "weight_hundredth_lb")
    }


def seeded_names_with_weights():
    """All seeded names that carry a weight (gear + starting equipment)."""
    names = {gear.name for gear in GENERAL_STORE_GEAR if gear.weight_lb is not None}
    names |= {name for name, lb in STARTING_EQUIPMENT_WEIGHTS.items() if lb is not None}
    return names


def test_dry_run_writes_nothing(club):
    """A dry run reports what it would do but writes nothing to the DB."""
    Item.objects.create(club=club, name="Rope", value_cp=100)
    Item.objects.create(club=club, name="Leather Armor", value_cp=1000)
    Item.objects.create(club=club, name="Odd Thing", value_cp=100)

    before = weights(club)
    out = run(club)

    assert "DRY RUN" in out
    assert weights(club) == before
    assert "not in club, skipping" in out


def test_apply_fills_blanks_only_for_seeded_names(club):
    """Apply fills blank weights for seeded names and leaves everything else."""
    Item.objects.create(club=club, name="Rope", value_cp=100)
    Item.objects.create(club=club, name="Leather Armor", value_cp=1000)
    Item.objects.create(club=club, name="Odd Thing", value_cp=100)

    out = run(club, apply=True)

    assert weights(club) == {"Rope": 500, "Leather Armor": 1000, "Odd Thing": None}
    assert "weight set to 10.00 lb" in out
    assert "Odd Thing" not in out


def test_never_overwrites_admin_weight(club):
    """A weight an admin set is never overwritten, even by the SRD value."""
    Item.objects.create(club=club, name="Rope", value_cp=100, weight_hundredth_lb=999)
    Item.objects.create(club=club, name="Torch", value_cp=1, weight_hundredth_lb=123)

    before = weights(club)
    out = run(club, apply=True)

    assert weights(club) == before
    assert "not overwritten" in out
    assert "weight set to" not in out


def test_second_run_does_nothing(club):
    """A second apply run fills nothing (idempotent)."""
    Item.objects.create(club=club, name="Rope", value_cp=100)

    run(club, apply=True)
    before = weights(club)
    out = run(club, apply=True)

    assert weights(club) == before
    assert "Weights filled: 0" in out


def test_retired_item_is_never_touched(club):
    """A retired item with a blank weight is skipped and left blank."""
    Item.objects.create(
        club=club, name="Leather Armor", value_cp=1000, retired=True, weight_hundredth_lb=None
    )

    out = run(club, apply=True)

    assert weights(club) == {"Leather Armor": None}
    assert "retired, skipping" in out


def test_other_club_untouched(club, other_club):
    """Backfilling one club does not affect another club."""
    Item.objects.create(club=club, name="Leather Armor", value_cp=1000)
    Item.objects.create(club=other_club, name="Leather Armor", value_cp=1000)

    run(club, apply=True)

    assert weights(club) == {"Leather Armor": 1000}
    assert weights(other_club) == {"Leather Armor": None}


def test_all_backfills_every_club(club, other_club):
    """--all backfills blank weights in every club."""
    Item.objects.create(club=club, name="Leather Armor", value_cp=1000)
    Item.objects.create(club=other_club, name="Leather Armor", value_cp=1000)

    out = run(club, apply=True, all_clubs=True)

    assert weights(club) == {"Leather Armor": 1000}
    assert weights(other_club) == {"Leather Armor": 1000}
    assert "club-a" in out or "club-b" in out or "All clubs done" in out


def test_club_and_all_required(club):
    """Neither --club nor --all is an error."""
    with pytest.raises(CommandError):
        call_command("seed_item_weights", stdout=StringIO())


def test_club_and_all_mutually_exclusive(club):
    """--club and --all together is an error."""
    with pytest.raises(CommandError):
        call_command("seed_item_weights", "--club", club.slug, "--all", stdout=StringIO())


def test_new_clubs_seed_with_weights(club):
    """New clubs seed General Store and starting-equipment items with weights.

    Pack-content items are created by pack seeding (which runs during club
    seeding) and now carry their SRD weight on creation.
    """
    seed_new_club(club)

    w = weights(club)
    assert w["Rope"] == 500  # general-store-only, 5 lb
    assert w["Sack"] == 50  # 0.5 lb, general-store-only
    assert w["Acid"] == 100  # 1 lb, general-store-only
    assert w["Chain"] == 1000  # 10 lb, general-store-only
    assert w["Arrows"] == 100  # 1 lb per 20 arrows (stacked, weight_units=20)
    assert w["Leather Armor"] == 1000  # starting equipment, 10 lb
    assert w["Longsword"] == 300  # starting equipment, 3 lb
    assert w["Backpack"] == 500  # pack content / starting equipment, 5 lb
    assert w["Torch"] == 100  # pack content, 1 lb
    assert w["Mirror"] == 50  # pack content, 1/2 lb
    assert w["Thieves' Tools"] == 100  # starting equipment, 1 lb
    assert w["Brewer's Supplies (Artisan's Tools)"] == 900  # artisan's tools, 9 lb
    assert w["Carpenter's Tools (Artisan's Tools)"] == 600  # artisan's tools, 6 lb
    assert w["Disguise Kit"] == 300  # other tools, 3 lb
    assert w["Herbalism Kit"] == 300  # other tools, 3 lb
    assert w["Navigator's Tools"] == 200  # other tools, 2 lb
    assert w["Drum (Musical Instrument)"] == 300  # instrument, 3 lb
    assert w["Flute (Musical Instrument)"] == 100  # instrument, 1 lb
    assert w["Mess kit"] == 100  # SRD 5.1 fallback, 1 lb
    assert w["Hammer"] == 300  # SRD 5.1 fallback, 3 lb
    assert w["Piton"] == 25  # SRD 5.1 fallback, 1/4 lb
    assert w["Spellbook"] == 300  # SRD 5.1 fallback, 3 lb
    # Items with no listed SRD weight stay blank
    assert w["Antitoxin"] is None


def test_all_seeded_weight_names_are_known(club):
    """Sanity check: every name the command would touch is a seeded name."""
    names = seeded_names_with_weights()
    gear_names = {gear.name for gear in GENERAL_STORE_GEAR}
    se_names = set(STARTING_EQUIPMENT_WEIGHTS)
    assert names <= gear_names | se_names


# =============================================================================
# Stale weight correction tests (U205)
# =============================================================================


def test_stale_stacked_weights_corrected(club):
    """Old per-unit stacked weights are corrected to bundle weights."""
    Item.objects.create(
        club=club,
        name="Ball Bearings",
        weight_hundredth_lb=100,
        weight_units=1,
        is_stacked=True,
        unit_name="ball bearing",
    )  # was 1 lb per ball bearing
    Item.objects.create(
        club=club,
        name="Caltrops",
        weight_hundredth_lb=100,
        weight_units=1,
        is_stacked=True,
        unit_name="caltrop",
    )  # was 1 lb per caltrop
    Item.objects.create(
        club=club,
        name="Spikes, Iron",
        weight_hundredth_lb=500,
        weight_units=1,
        is_stacked=True,
        unit_name="iron spike",
    )  # was 5 lb per spike
    Item.objects.create(
        club=club,
        name="Crossbow Bolts",
        weight_hundredth_lb=10,
        weight_units=1,
        is_stacked=True,
        unit_name="crossbow bolt",
    )  # was 0.1 lb per bolt
    Item.objects.create(
        club=club,
        name="Arrows",
        weight_hundredth_lb=5,
        weight_units=1,
        is_stacked=True,
        unit_name="arrow",
    )  # was 0.05 lb per arrow

    run(club, apply=True)

    w = weights(club)
    # Ball Bearings: 1.00 lb per 1 ball bearing -> 2 lb per 1000
    assert w["Ball Bearings"] == 200
    # Caltrops: 1.00 lb per 1 caltrop -> 2 lb per 20
    assert w["Caltrops"] == 200
    # Spikes Iron: 5.00 lb per 1 spike -> 5 lb per 10
    assert w["Spikes, Iron"] == 500
    # Crossbow Bolts: 0.10 lb per 1 bolt -> 1.5 lb per 20
    assert w["Crossbow Bolts"] == 150
    # Arrows: 0.05 lb per 1 arrow -> 1 lb per 20
    assert w["Arrows"] == 100


def test_admin_value_not_overwritten(club):
    """An admin-set weight that is not a stale value is never overwritten."""
    Item.objects.create(
        club=club,
        name="Arrows",
        weight_hundredth_lb=999,
        weight_units=1,
        is_stacked=True,
        unit_name="arrow",
    )

    out = run(club, apply=True)

    w = weights(club)
    assert w["Arrows"] == 999
    assert "not overwritten" in out


def test_blank_weight_filled_for_stacked(club):
    """A blank weight for a stacked seeded item gets the correct bundle weight."""
    Item.objects.create(
        club=club,
        name="Arrows",
        weight_hundredth_lb=None,
        weight_units=20,
        is_stacked=True,
        unit_name="arrow",
    )

    run(club, apply=True)

    w = weights(club)
    assert w["Arrows"] == 100


def test_dry_run_writes_nothing_for_stale(club):
    """Dry run reports stale corrections but writes nothing."""
    Item.objects.create(
        club=club,
        name="Ball Bearings",
        weight_hundredth_lb=100,
        weight_units=1,
        is_stacked=True,
        unit_name="ball bearing",
    )

    before = weights(club)
    out = run(club)

    assert "DRY RUN" in out
    assert weights(club) == before


def test_second_apply_changes_nothing_for_stale(club):
    """A second apply after stale correction changes nothing (idempotent)."""
    Item.objects.create(
        club=club,
        name="Ball Bearings",
        weight_hundredth_lb=100,
        weight_units=1,
        is_stacked=True,
        unit_name="ball bearing",
    )

    run(club, apply=True)
    w1 = weights(club)
    assert w1["Ball Bearings"] == 200

    out = run(club, apply=True)
    w2 = weights(club)
    assert w2 == w1
    assert "Weights corrected: 0" in out


def test_blank_fill_non_stacked_keeps_weight_units_one(club):
    """Blank-fill for a non-stacked item keeps weight_units = 1."""
    Item.objects.create(
        club=club,
        name="Arrows",
        weight_hundredth_lb=None,
        is_stacked=False,
    )

    run(club, apply=True)

    arrows = Item.objects.get(club=club, name="Arrows")
    assert arrows.weight_hundredth_lb == 100  # 1 lb per 20 from seed
    assert arrows.weight_units == 1  # non-stacked keeps default 1


SRD_FIX_WEIGHTS = {
    "Waterskin": 500,
    "Manacles": 600,
    "Pole": 700,
    "Pot, Iron": 1000,
    "Ram, Portable": 3500,
    "Lantern, Bullseye": 200,
    "Barrel": 7000,
    "Bottle, Glass": 200,
    "Bucket": 200,
    "Case, Crossbow Bolt": 100,
    "Flask": 100,
    "Hunting Trap": 2500,
    "Jug": 400,
    "Net": 300,
    "Crystal (Arcane Focus)": 100,
    "Orb (Arcane Focus)": 300,
    "Rod (Arcane Focus)": 200,
    "Staff (Arcane Focus)": 400,
    "Wand (Arcane Focus)": 100,
    "Staff (Druidic Focus)": 400,
    "Yew Wand (Druidic Focus)": 100,
    "Common Clothes": 300,
    "Merchant's Scale": 300,
}
OLD_WEIGHTS = {
    "Waterskin": 100,
    "Manacles": 200,
    "Pole": 400,
    "Pot, Iron": 200,
    "Ram, Portable": 3000,
    "Lantern, Bullseye": 300,
    "Emblem (Holy Symbol)": 500,
}


def _w(club, name):
    return Item.objects.get(club=club, name=name).weight_hundredth_lb


def _run(club, apply=True):
    args = ["--club", club.slug] + (["--apply"] if apply else [])
    call_command("seed_item_weights", *args, stdout=StringIO())


@pytest.fixture
def stale_club(club):
    seed_new_club(club)
    Item.objects.filter(club=club, name__in=OLD_WEIGHTS).update(weight_hundredth_lb=None)
    for name, old in OLD_WEIGHTS.items():
        Item.objects.filter(club=club, name=name).update(weight_hundredth_lb=old)
    Item.objects.filter(
        club=club, name__in=[n for n in SRD_FIX_WEIGHTS if n not in OLD_WEIGHTS]
    ).update(weight_hundredth_lb=None)
    return club


@pytest.mark.story("U154")
def test_fresh_club_has_srd_weights(club):
    seed_new_club(club)
    for name, weight in SRD_FIX_WEIGHTS.items():
        assert _w(club, name) == weight, name
    assert _w(club, "Emblem (Holy Symbol)") is None


@pytest.mark.story("U154")
def test_apply_fills_and_corrects(stale_club):
    _run(stale_club)
    for name, weight in SRD_FIX_WEIGHTS.items():
        assert _w(stale_club, name) == weight, name
    assert _w(stale_club, "Emblem (Holy Symbol)") is None


@pytest.mark.story("U154")
def test_club_edits_are_kept(stale_club):
    Item.objects.filter(club=stale_club, name="Waterskin").update(weight_hundredth_lb=300)
    Item.objects.filter(club=stale_club, name="Emblem (Holy Symbol)").update(
        weight_hundredth_lb=400
    )
    _run(stale_club)
    assert _w(stale_club, "Waterskin") == 300
    assert _w(stale_club, "Emblem (Holy Symbol)") == 400
    assert _w(stale_club, "Manacles") == 600


@pytest.mark.story("U154")
def test_dry_run_writes_nothing_and_second_apply_is_noop(stale_club):
    _run(stale_club, apply=False)
    assert _w(stale_club, "Waterskin") == 100
    assert _w(stale_club, "Emblem (Holy Symbol)") == 500
    _run(stale_club)
    _run(stale_club)
    assert _w(stale_club, "Waterskin") == 500
    assert _w(stale_club, "Emblem (Holy Symbol)") is None
