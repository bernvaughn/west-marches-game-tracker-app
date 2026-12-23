"""SRD 5.1 lines on the 2014 Warlock, Ranger, Rogue and Acolyte kits (U366)."""

from io import StringIO

import pytest
from django.core.management import call_command

from accounts.club_seeding import seed_new_club
from core.catch_up import KEYS
from core.models import ClubCatchUp
from items.models import Item
from starting_equipment.management.commands.fix_srd_2014_kit_lines import (
    NEW_POUCH,
    NEW_QUIVER,
    NEW_WARLOCK,
    OLD_ACOLYTE,
    OLD_RANGER,
    OLD_ROGUE,
    OLD_WARLOCK,
)
from starting_equipment.models import (
    StartingEquipmentBackgroundEntry,
    StartingEquipmentClassEntry,
    StartingEquipmentClassLine,
)
from starting_equipment.seeding import DEFAULT_TEMPLATE_NAME, LEGACY_TEMPLATE_NAME

pytestmark = [pytest.mark.django_db, pytest.mark.story("U366")]

CATCH_UP = "fix_srd_2014_kit_lines"
KEY = "srd_2014_kit_lines"

CLASS_CASES = [
    ("Warlock", OLD_WARLOCK, NEW_WARLOCK),
    ("Ranger", OLD_RANGER, NEW_QUIVER),
    ("Rogue", OLD_ROGUE, NEW_QUIVER),
]


def _run(club, *flags):
    out = StringIO()
    call_command(CATCH_UP, "--club", club.slug, *flags, stdout=out)
    return out.getvalue()


def _class_entry(club, name, template=LEGACY_TEMPLATE_NAME):
    return StartingEquipmentClassEntry.objects.get(
        template__club=club, template__name=template, class_option__name=name
    )


def _acolyte(club):
    return StartingEquipmentBackgroundEntry.objects.get(
        template__club=club,
        template__name=LEGACY_TEMPLATE_NAME,
        background_option__name="Acolyte",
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


def _set_lines(club, entry, lines):
    entry.lines.all().delete()
    for item_name, qty, is_choice, group in lines:
        StartingEquipmentClassLine.objects.create(
            class_entry=entry,
            item=Item.objects.get(club=club, name=item_name),
            quantity=qty,
            is_choice=is_choice,
            choice_group=group,
        )


@pytest.fixture
def old_club(seeded):
    """A club that holds the old seeded lines of the four entries."""
    for name, old, _new in CLASS_CASES:
        _set_lines(seeded, _class_entry(seeded, name), old)
    entry = _acolyte(seeded)
    for line in list(entry.lines.order_by("id"))[len(OLD_ACOLYTE) :]:
        line.delete()
    ClubCatchUp.objects.filter(club=seeded, key=KEY).delete()
    return seeded


def test_new_club_2014_template_has_the_four_changes(seeded):
    """Warlock and Rogue kits were reshaped later (U881), so they are checked by content."""
    ranger = _class_entry(seeded, "Ranger")
    assert _lines(ranger) == OLD_RANGER + NEW_QUIVER
    warlock = _lines(_class_entry(seeded, "Warlock"))
    assert [n for n, _q, _c, g in warlock if g == "simple_weapon"] == [n for n, *_ in NEW_WARLOCK]
    assert "Quiver" in [n for n, *_ in _lines(_class_entry(seeded, "Rogue"))]
    assert _lines(_acolyte(seeded)) == OLD_ACOLYTE + NEW_POUCH
    assert _acolyte(seeded).coins_cp == 1500


def test_new_club_2024_template_is_unchanged(seeded):
    warlock = _lines(_class_entry(seeded, "Warlock", DEFAULT_TEMPLATE_NAME))
    assert not any(group == "simple_weapon" for *_, group in warlock)


def test_dry_run_writes_nothing(old_club):
    out = _run(old_club)
    assert "Kits extended: 4" in out
    assert _lines(_class_entry(old_club, "Warlock")) == OLD_WARLOCK
    assert _lines(_acolyte(old_club)) == OLD_ACOLYTE
    assert not ClubCatchUp.objects.filter(club=old_club, key=KEY).exists()


def test_apply_adds_lines_records_key_and_is_idempotent(old_club):
    _run(old_club, "--apply")
    for name, old, new in CLASS_CASES:
        assert _lines(_class_entry(old_club, name)) == old + new
    assert _lines(_acolyte(old_club)) == OLD_ACOLYTE + NEW_POUCH
    out = _run(old_club, "--apply")
    assert "Kits extended: 0" in out
    assert "already done" in out
    for name, old, new in CLASS_CASES:
        assert _lines(_class_entry(old_club, name)) == old + new
    assert KEY in KEYS
    assert ClubCatchUp.objects.filter(club=old_club, key=KEY).exists()


def test_edited_entry_is_kept_and_others_fixed(old_club):
    entry = _class_entry(old_club, "Ranger")
    entry.lines.order_by("id").first().delete()
    out = _run(old_club, "--apply")
    assert "Ranger: lines kept (club edit)" in out
    assert "Quiver" not in [n for n, *_ in _lines(_class_entry(old_club, "Ranger"))]
    assert _lines(_class_entry(old_club, "Rogue")) == OLD_ROGUE + NEW_QUIVER


def test_new_club_changes_nothing(seeded):
    """Warlock and Rogue hold the U881 lines, so this command keeps them."""
    out = _run(seeded, "--apply")
    assert "Kits extended: 0" in out
    assert "Kits kept (club edit): 2" in out
