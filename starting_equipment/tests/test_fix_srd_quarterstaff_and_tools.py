"""SRD Quarterstaff price, missing tools and instruments, and the catch-up (U366, U367)."""

from io import StringIO

import pytest
from django.core.management import call_command

from accounts.club_seeding import seed_new_club
from core.catch_up import KEYS
from items.models import Item
from starting_equipment.management.commands.fix_srd_quarterstaff_and_tools import (
    OLD_BARD_2014,
    OLD_BARD_2024,
    OLD_MONK_2024,
)
from starting_equipment.models import StartingEquipmentClassEntry, StartingEquipmentClassLine
from starting_equipment.seeding import DEFAULT_TEMPLATE_NAME, LEGACY_TEMPLATE_NAME

pytestmark = [pytest.mark.django_db, pytest.mark.story("U366")]

CATCH_UP = "fix_srd_quarterstaff_and_tools"

NEW_ITEMS = {
    "Alchemist's Supplies (Artisan's Tools)": (5000, 8),
    "Cartographer's Tools (Artisan's Tools)": (1500, 6),
    "Cobbler's Tools (Artisan's Tools)": (500, 5),
    "Cook's Utensils (Artisan's Tools)": (100, 8),
    "Glassblower's Tools (Artisan's Tools)": (3000, 5),
    "Jeweler's Tools (Artisan's Tools)": (2500, 2),
    "Painter's Supplies (Artisan's Tools)": (1000, 5),
    "Bagpipes (Musical Instrument)": (3000, 6),
    "Dulcimer (Musical Instrument)": (2500, 10),
    "Pan Flute (Musical Instrument)": (1200, 2),
    "Shawm (Musical Instrument)": (200, 1),
    "Viol (Musical Instrument)": (3000, 1),
    "Poisoner's Kit": (5000, 2),
}


def _run(club, *flags):
    out = StringIO()
    call_command(CATCH_UP, "--club", club.slug, *flags, stdout=out)
    return out.getvalue()


def _entry(club, template, class_name):
    return StartingEquipmentClassEntry.objects.get(
        template__club=club, template__name=template, class_option__name=class_name
    )


def _lines(entry):
    return [
        (ln.item.name, ln.quantity, ln.is_choice, ln.choice_group)
        for ln in entry.lines.select_related("item").order_by("id")
    ]


@pytest.fixture
def seeded(club):
    seed_new_club(club)
    return club


@pytest.fixture
def old_club(seeded):
    """A club that holds the old seeded Quarterstaff price, kit lines and no new items."""
    Item.objects.filter(club=seeded, name="Quarterstaff").update(value_cp=200)
    for template, class_name, old in [
        (DEFAULT_TEMPLATE_NAME, "Bard", OLD_BARD_2024),
        (DEFAULT_TEMPLATE_NAME, "Monk", OLD_MONK_2024),
        (LEGACY_TEMPLATE_NAME, "Bard", OLD_BARD_2014),
    ]:
        entry = _entry(seeded, template, class_name)
        keep = len(old)
        for line in list(entry.lines.order_by("id"))[keep:]:
            line.delete()
    Item.objects.filter(club=seeded, name__in=NEW_ITEMS).delete()
    return seeded


def test_new_club_has_srd_quarterstaff_and_new_items(seeded):
    assert Item.objects.get(club=seeded, name="Quarterstaff").value_cp == 20
    for name, (cp, weight) in NEW_ITEMS.items():
        item = Item.objects.get(club=seeded, name=name)
        assert item.value_cp == cp, name
        assert item.weight_hundredth_lb == weight * 100, name
        assert item.is_srd, name


def test_new_club_kits_offer_every_srd_option(seeded):
    bard = _entry(seeded, DEFAULT_TEMPLATE_NAME, "Bard").lines.filter(choice_group="instrument")
    assert bard.count() == 10
    assert bard.order_by("id").first().item.name == "Lute (Musical Instrument)"
    monk = _entry(seeded, DEFAULT_TEMPLATE_NAME, "Monk").lines.filter(
        choice_group="tools_or_instrument"
    )
    assert monk.count() == 17 + 10
    old_bard = _entry(seeded, LEGACY_TEMPLATE_NAME, "Bard").lines.filter(choice_group="instrument")
    assert old_bard.count() == 10
    assert old_bard.order_by("id").first().item.name == "Lute (Musical Instrument)"


def test_catch_up_dry_run_writes_nothing(old_club):
    _run(old_club)

    assert Item.objects.get(club=old_club, name="Quarterstaff").value_cp == 200
    assert not Item.objects.filter(club=old_club, name="Viol (Musical Instrument)").exists()
    entry = _entry(old_club, DEFAULT_TEMPLATE_NAME, "Bard")
    assert _lines(entry) == OLD_BARD_2024


def test_catch_up_apply_fixes_old_club_and_is_stable(old_club):
    _run(old_club, "--apply")

    assert Item.objects.get(club=old_club, name="Quarterstaff").value_cp == 20
    for name in NEW_ITEMS:
        assert Item.objects.filter(club=old_club, name=name, is_srd=True).exists(), name
    bard = _entry(old_club, DEFAULT_TEMPLATE_NAME, "Bard")
    assert _lines(bard)[: len(OLD_BARD_2024)] == OLD_BARD_2024
    assert bard.lines.filter(choice_group="instrument").count() == 10
    monk = _entry(old_club, DEFAULT_TEMPLATE_NAME, "Monk")
    assert monk.lines.filter(choice_group="tools_or_instrument").count() == 27
    old_bard = _entry(old_club, LEGACY_TEMPLATE_NAME, "Bard")
    assert old_bard.lines.filter(choice_group="instrument").count() == 10

    before = StartingEquipmentClassLine.objects.filter(class_entry__template__club=old_club).count()
    _run(old_club, "--apply")
    after = StartingEquipmentClassLine.objects.filter(class_entry__template__club=old_club).count()
    assert before == after
    assert Item.objects.get(club=old_club, name="Quarterstaff").value_cp == 20


def test_catch_up_keeps_club_edits(old_club):
    Item.objects.filter(club=old_club, name="Quarterstaff").update(value_cp=25)
    entry = _entry(old_club, DEFAULT_TEMPLATE_NAME, "Monk")
    entry.lines.order_by("id").last().delete()

    out = _run(old_club, "--apply")

    assert Item.objects.get(club=old_club, name="Quarterstaff").value_cp == 25
    assert entry.lines.filter(choice_group="tools_or_instrument").count() == 14
    assert "lines kept (club edit)" in out
    assert (
        _entry(old_club, DEFAULT_TEMPLATE_NAME, "Bard")
        .lines.filter(choice_group="instrument")
        .count()
        == 10
    )


def test_catch_up_key_is_registered():
    assert "srd_quarterstaff_tools" in KEYS
