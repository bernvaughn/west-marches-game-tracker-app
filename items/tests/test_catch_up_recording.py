"""The item catch-up commands record their runs for each club they covered."""

from io import StringIO

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from core.catch_up import ENTRIES
from core.models import ClubCatchUp
from items.models import Item
from items.pack_seeding import PackSeedingError

pytestmark = [pytest.mark.django_db, pytest.mark.story("U504")]

APPLY_COMMANDS = [
    "convert_seeded_bundles",
    "rename_seeded_items",
    "seed_item_weights",
    "seed_item_tags",
    "seed_enchantments",
]
ALL_COMMANDS = ["seed_item_weights", "seed_item_tags", "seed_enchantments"]


def _keys(club):
    return set(ClubCatchUp.objects.filter(club=club).values_list("key", flat=True))


def _expected(command):
    keys = {e.key for e in ENTRIES if e.command == command}
    assert keys
    return keys


def _run(*args):
    call_command(*args, stdout=StringIO())


@pytest.mark.parametrize("command", APPLY_COMMANDS)
def test_apply_records_keys(club, command):
    _run(command, "--club", club.slug, "--apply")
    assert _keys(club) == _expected(command)


@pytest.mark.parametrize("command", APPLY_COMMANDS)
def test_dry_run_records_nothing(club, command):
    _run(command, "--club", club.slug)
    assert _keys(club) == set()


def test_seed_pack_containers_records_keys(club):
    _run("seed_pack_containers", "--club", club.slug)
    assert _keys(club) == _expected("seed_pack_containers")


def test_seed_pack_containers_dry_run_records_nothing(club):
    _run("seed_pack_containers", "--club", club.slug, "--dry-run")
    assert _keys(club) == set()


@pytest.mark.parametrize("command", ALL_COMMANDS)
def test_all_apply_records_every_club(club, other_club, command):
    _run(command, "--all", "--apply")
    assert _keys(club) == _expected(command)
    assert _keys(other_club) == _expected(command)


@pytest.mark.parametrize("command", ALL_COMMANDS)
def test_all_dry_run_records_nothing(club, other_club, command):
    _run(command, "--all")
    assert _keys(club) == set()
    assert _keys(other_club) == set()


def test_refused_conversion_records_nothing(club):
    Item.objects.create(club=club, name="Arrows (20)", value_cp=100)
    Item.objects.create(club=club, name="Arrows (20)", value_cp=100)
    with pytest.raises(CommandError):
        _run("convert_seeded_bundles", "--club", club.slug, "--apply")
    assert _keys(club) == set()


def test_failed_pack_seeding_records_nothing(club, monkeypatch):
    def boom(*args, **kwargs):
        raise PackSeedingError("boom")

    monkeypatch.setattr("items.management.commands.seed_pack_containers.seed_pack_containers", boom)
    with pytest.raises(CommandError):
        _run("seed_pack_containers", "--club", club.slug)
    assert _keys(club) == set()
