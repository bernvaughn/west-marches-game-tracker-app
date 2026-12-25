"""SRD Common magic items in the catalogue (U1265-U1269)."""

from io import StringIO

import pytest
from django.core.management import call_command

from accounts.club_seeding import seed_new_club
from accounts.models import Club
from accounts.starter_content import seed_starter_content
from core.models import ClubCatchUp
from downtime.models import DowntimeEntry, DowntimeEntryItem
from items.models import Item
from items.picker import search_items
from items.srd_common_magic import SRD_COMMON_MAGIC, seed_srd_common_magic
from shops.models import ShopStock
from starting_equipment.magic import pickable_items

pytestmark = pytest.mark.django_db

NAMES = ["Potion of Healing", "Potion of Climbing", "Bead of Nourishment"]


@pytest.fixture
def fresh(club):
    seed_new_club(club)
    return club


def run(*args):
    out = StringIO()
    call_command("seed_srd_common_magic", *args, stdout=out)
    return out.getvalue()


def test_data_starts_with_potion_of_healing():
    assert [r.name for r in SRD_COMMON_MAGIC] == NAMES


@pytest.mark.story("U1265")
def test_new_club_has_the_common_items(fresh):
    items = {i.name: i for i in Item.objects.filter(club=fresh, name__in=NAMES)}
    assert set(items) == set(NAMES)
    for item in items.values():
        assert item.rarity == "common"
        assert item.value_cp == 5000
        assert item.is_srd
    assert items["Potion of Healing"].weight_hundredth_lb == 50
    assert items["Potion of Healing"].magic_type == "potion"
    assert items["Bead of Nourishment"].magic_type == "wondrous"


@pytest.mark.story("U1265")
def test_odd_jobs_pays_a_potion_in_a_new_club(fresh):
    seed_starter_content(fresh)
    entry = DowntimeEntry.objects.get(action__club=fresh, label="Paid in stock")
    assert entry.coins == 0
    assert [i.item.name for i in DowntimeEntryItem.objects.filter(entry=entry)] == [
        "Potion of Healing"
    ]


@pytest.mark.story("U1266")
def test_search_potion_finds_potion_of_healing(fresh):
    names = {i.name for i in search_items(fresh, None, "potion")}
    assert {"Potion of Healing", "Potion of Climbing"} <= names


@pytest.mark.story("U1267")
def test_common_items_are_pickable_as_starting_magic(fresh):
    names = {i.name for i in pickable_items(fresh, None, "common")}
    assert set(NAMES) <= names


@pytest.mark.story("U1268")
def test_seeder_keeps_existing_names_and_is_idempotent(club):
    Item.objects.create(club=club, name="potion of healing", value_cp=7, retired=True)
    result = seed_srd_common_magic(club)
    assert result.kept == ["Potion of Healing"]
    assert result.created == ["Potion of Climbing", "Bead of Nourishment"]
    kept = Item.objects.get(club=club, name="potion of healing")
    assert kept.value_cp == 7
    assert kept.retired
    assert seed_srd_common_magic(club).created == []
    assert Item.objects.filter(club=club).count() == 3


@pytest.mark.story("U1268")
def test_command_dry_run_writes_nothing(club):
    out = run("--club", club.slug)
    assert "DRY RUN" in out
    assert Item.objects.filter(club=club).count() == 0
    assert not ClubCatchUp.objects.filter(club=club).exists()


@pytest.mark.story("U1268")
def test_command_apply_all_covers_every_club(club):
    other = Club.objects.create(name="Club B", slug="club-b")
    run("--all", "--apply")
    for c in (club, other):
        assert Item.objects.filter(club=c, name__in=NAMES).count() == 3
        assert ClubCatchUp.objects.filter(club=c, key="srd_common_magic").exists()
    assert "kept" in run("--club", club.slug, "--apply")


@pytest.mark.story("U1269")
def test_general_store_does_not_stock_the_items(fresh):
    assert not ShopStock.objects.filter(shop__club=fresh, item__name__in=NAMES).exists()
