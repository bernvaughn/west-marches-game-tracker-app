"""SRD prices and the SRD-only 2014 background kits (U366)."""

from io import StringIO

import pytest
from django.core.management import call_command

from accounts.club_seeding import seed_new_club
from core.catch_up import KEYS
from items.models import Item
from starting_equipment.management.commands.fix_srd_prices_and_2014_kits import (
    OLD_BACKGROUND_KITS,
    OLD_LEGACY_TEMPLATE_DESCRIPTION,
)
from starting_equipment.models import (
    StartingEquipmentBackgroundEntry,
    StartingEquipmentBackgroundLine,
    StartingEquipmentTemplate,
)
from starting_equipment.seeding import (
    BACKGROUND_EQUIPMENT,
    LEGACY_TEMPLATE_DESCRIPTION,
    LEGACY_TEMPLATE_NAME,
    REPLACED_PRICES_CP,
)

pytestmark = pytest.mark.story("U366")

SRD_PRICES = {
    "Carpenter's Tools (Artisan's Tools)": 800,
    "Leatherworker's Tools (Artisan's Tools)": 500,
    "Mason's Tools (Artisan's Tools)": 1000,
    "Potter's Tools (Artisan's Tools)": 1000,
    "Tinker's Tools (Artisan's Tools)": 5000,
    "Weaver's Tools (Artisan's Tools)": 100,
    "Woodcarver's Tools (Artisan's Tools)": 100,
    "Lyre (Musical Instrument)": 3000,
    "Dice (Gaming Set)": 10,
    "Playing Cards (Gaming Set)": 50,
}
NON_SRD_ITEMS = [
    "Uniform",
    "Insignia of Rank",
    "Scroll of Pedigree",
    "Dark Common Clothes",
    "Walking Stick",
]
SRD_CATALOGUE_ITEMS = [
    "Disguise Kit",
    "Forgery Kit",
    "Navigator's Tools",
    "Merchant's Scale",
    "Signet Ring",
]
CATCH_UP = "fix_srd_prices_and_2014_kits"


def _run(club, *flags):
    out = StringIO()
    call_command(CATCH_UP, "--club", club.slug, *flags, stdout=out)
    return out.getvalue()


def _entry(club, background):
    return StartingEquipmentBackgroundEntry.objects.get(
        template__club=club,
        template__name=LEGACY_TEMPLATE_NAME,
        background_option__name=background,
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
    """A club that still holds the old seeded prices, kits and description."""
    for name, old_cp in REPLACED_PRICES_CP.items():
        Item.objects.filter(club=seeded, name=name).update(value_cp=old_cp)
    for background, lines in OLD_BACKGROUND_KITS.items():
        entry = _entry(seeded, background)
        entry.lines.all().delete()
        for name, qty, is_choice, group in lines:
            item, _ = Item.objects.get_or_create(club=seeded, name=name, defaults={"value_cp": 100})
            StartingEquipmentBackgroundLine.objects.create(
                background_entry=entry,
                item=item,
                quantity=qty,
                is_choice=is_choice,
                choice_group=group,
            )
    StartingEquipmentTemplate.objects.filter(club=seeded, name=LEGACY_TEMPLATE_NAME).update(
        description=OLD_LEGACY_TEMPLATE_DESCRIPTION
    )
    return seeded


@pytest.mark.django_db
def test_new_club_has_srd_prices(seeded):
    for name, cp in SRD_PRICES.items():
        assert Item.objects.get(club=seeded, name=name).value_cp == cp, name


@pytest.mark.django_db
def test_new_club_catalogue_has_srd_items_and_no_non_srd_kit_items(seeded):
    names = set(Item.objects.filter(club=seeded).values_list("name", flat=True))
    assert set(SRD_CATALOGUE_ITEMS) <= names
    assert not set(NON_SRD_ITEMS) & names


@pytest.mark.django_db
def test_2014_template_keeps_acolyte_and_gives_other_backgrounds_coins_only(seeded):
    template = StartingEquipmentTemplate.objects.get(club=seeded, name=LEGACY_TEMPLATE_NAME)
    assert template.description == LEGACY_TEMPLATE_DESCRIPTION
    assert _lines(_entry(seeded, "Acolyte")) == [
        ("Amulet (Holy Symbol)", 1, False, ""),
        ("Prayer Book", 1, False, ""),
        ("Incense (5 sticks)", 1, False, ""),
        ("Vestments", 1, False, ""),
        ("Common Clothes", 1, False, ""),
        ("Pouch", 1, False, ""),
    ]
    others = [n for n in BACKGROUND_EQUIPMENT if n != "Acolyte"]
    assert len(others) == 15
    for name in others:
        entry = _entry(seeded, name)
        assert entry.coins_cp == BACKGROUND_EQUIPMENT[name]["coins_cp"] > 0, name
        assert not entry.lines.exists(), name


@pytest.mark.django_db
def test_catch_up_dry_run_writes_nothing(old_club):
    _run(old_club)
    assert Item.objects.get(club=old_club, name="Lyre (Musical Instrument)").value_cp == 300
    assert _entry(old_club, "Soldier").lines.count() == 5
    assert not old_club.catch_ups.filter(key="srd_prices_2014_kits").exists()


@pytest.mark.django_db
def test_catch_up_apply_fixes_old_club_and_is_stable(old_club):
    _run(old_club, "--apply")

    for name, cp in SRD_PRICES.items():
        assert Item.objects.get(club=old_club, name=name).value_cp == cp, name
    for name in BACKGROUND_EQUIPMENT:
        entry = _entry(old_club, name)
        assert entry.coins_cp == BACKGROUND_EQUIPMENT[name]["coins_cp"]
        assert bool(entry.lines.exists()) == (name == "Acolyte"), name
    incense = _entry(old_club, "Acolyte").lines.get(item__name="Incense (5 sticks)")
    assert incense.quantity == 1
    template = StartingEquipmentTemplate.objects.get(club=old_club, name=LEGACY_TEMPLATE_NAME)
    assert template.description == LEGACY_TEMPLATE_DESCRIPTION
    assert old_club.catch_ups.filter(key="srd_prices_2014_kits").exists()

    before = list(Item.objects.filter(club=old_club).values_list("pk", "value_cp").order_by("pk"))
    _run(old_club, "--apply")
    after = list(Item.objects.filter(club=old_club).values_list("pk", "value_cp").order_by("pk"))
    assert before == after
    assert _entry(old_club, "Acolyte").lines.count() == 5


@pytest.mark.django_db
def test_catch_up_keeps_club_edits(old_club):
    Item.objects.filter(club=old_club, name="Lyre (Musical Instrument)").update(value_cp=2500)
    soldier = _entry(old_club, "Soldier")
    soldier.lines.filter(item__name="Common Clothes").update(quantity=3)
    _entry(old_club, "Acolyte").lines.filter(item__name="Prayer Book").delete()
    StartingEquipmentTemplate.objects.filter(club=old_club, name=LEGACY_TEMPLATE_NAME).update(
        description="Our own kits."
    )

    out = _run(old_club, "--apply")

    assert Item.objects.get(club=old_club, name="Lyre (Musical Instrument)").value_cp == 2500
    assert "kept (club edit)" in out
    assert _entry(old_club, "Soldier").lines.count() == 5
    assert _entry(old_club, "Acolyte").lines.get(item__name="Incense (5 sticks)").quantity == 5
    template = StartingEquipmentTemplate.objects.get(club=old_club, name=LEGACY_TEMPLATE_NAME)
    assert template.description == "Our own kits."
    # The untouched rows are still fixed.
    assert Item.objects.get(club=old_club, name="Dice (Gaming Set)").value_cp == 10
    assert not _entry(old_club, "Noble").lines.exists()


@pytest.mark.django_db
def test_rename_still_recognises_an_item_at_the_old_price(seeded):
    old = Item.objects.get(club=seeded, name="Lyre (Musical Instrument)")
    Item.objects.filter(pk=old.pk).update(name="Lyre", value_cp=300)

    call_command("rename_seeded_items", "--club", seeded.slug, "--apply", stdout=StringIO())

    assert Item.objects.get(pk=old.pk).name == "Lyre (Musical Instrument)"


def test_catch_up_key_is_registered():
    assert "srd_prices_2014_kits" in KEYS
