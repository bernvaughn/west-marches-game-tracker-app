"""Tests for the fix_srd_pack_contents catch-up command (U112)."""

from io import StringIO

import pytest
from django.core.management import call_command

from core.models import ClubCatchUp
from items.management.commands.fix_srd_pack_contents import OLD_PACKS
from items.models import ContainerSlot, ContainerSlotOption, Item

pytestmark = [pytest.mark.django_db, pytest.mark.story("U112")]


def _old_pack(club, pack_name, stacked=True):
    """Build a pack by hand the way the old seed did."""
    pack = Item.objects.create(club=club, name=pack_name, value_cp=1000, is_container=True)
    for position, options in enumerate(OLD_PACKS[pack_name]):
        slot = ContainerSlot.objects.create(
            container=pack, chance_pct=100, unknown=False, position=position
        )
        for name, lo, hi in options:
            item = Item.objects.filter(club=club, name=name).first()
            if item is None:
                item = Item.objects.create(club=club, name=name, value_cp=10)
            ContainerSlotOption.objects.create(
                slot=slot, item=item, qty_min=lo, qty_max=hi, weight=1
            )
    return pack


def _contents(pack):
    return {o.item.name: o.qty_min for s in pack.slots.all() for o in s.options.all()}


def _run(club, *args):
    out = StringIO()
    call_command("fix_srd_pack_contents", "--club", club.slug, *args, stdout=out)
    return out.getvalue()


def test_old_pack_is_rebuilt(club):
    _old_pack(club, "Priest's Pack")
    _run(club, "--apply")
    pack = Item.objects.get(club=club, name="Priest's Pack")
    assert _contents(pack) == {
        "Backpack": 1,
        "Blanket": 1,
        "Holy Water": 1,
        "Lamp": 1,
        "Ration": 7,
        "Robe": 1,
        "Tinderbox": 1,
    }
    assert ClubCatchUp.objects.filter(club=club, key="srd_pack_contents").exists()
    # Old pack-only items stay.
    assert Item.objects.filter(club=club, name="Censer").exists()


def test_second_apply_changes_nothing(club):
    _old_pack(club, "Priest's Pack")
    _run(club, "--apply")
    before = list(ContainerSlotOption.objects.values_list("pk", flat=True))
    out = _run(club, "--apply")
    assert "already current" in out
    assert list(ContainerSlotOption.objects.values_list("pk", flat=True)) == before


def test_edited_pack_is_kept(club):
    pack = _old_pack(club, "Priest's Pack")
    option = ContainerSlotOption.objects.filter(slot__container=pack).first()
    option.qty_min = option.qty_max = 3
    option.save()
    out = _run(club, "--apply")
    assert "kept" in out
    assert "Censer" in _contents(Item.objects.get(pk=pack.pk))


def test_dry_run_writes_and_records_nothing(club):
    pack = _old_pack(club, "Priest's Pack")
    Item.objects.create(club=club, name="Bell", value_cp=10)
    _run(club)
    assert "Censer" in _contents(Item.objects.get(pk=pack.pk))
    assert Item.objects.get(club=club, name="Bell").value_cp == 10
    assert not ClubCatchUp.objects.filter(club=club, key="srd_pack_contents").exists()


def test_bell_fixed_only_while_old_price(club):
    bell = Item.objects.create(club=club, name="Bell", value_cp=10)
    _run(club, "--apply")
    bell.refresh_from_db()
    assert bell.value_cp == 100
    bell.value_cp = 50
    bell.save()
    _run(club, "--apply")
    bell.refresh_from_db()
    assert bell.value_cp == 50


def test_plain_ball_bearings_keeps_the_burglars_pack(club):
    pack = _old_pack(club, "Burglar's Pack")
    Item.objects.create(club=club, name="Ball Bearings", value_cp=100, is_stacked=False)
    out = _run(club, "--apply")
    assert "not a stacked item" in out
    assert "Hammer" in _contents(Item.objects.get(pk=pack.pk))
