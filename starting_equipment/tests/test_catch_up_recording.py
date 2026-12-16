"""The starting equipment catch-up commands record their runs for each club."""

from io import StringIO

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from core.models import ClubCatchUp
from starting_equipment.edition_templates import catch_up_club as real_catch_up_club
from starting_equipment.management.commands import (
    seed_rules_edition_templates,
    seed_starting_equipment,
)
from starting_equipment.seeding import StartingEquipmentSeedError, seed_default_starting_equipment

pytestmark = [pytest.mark.django_db, pytest.mark.story("U504")]


def keys(club):
    return set(ClubCatchUp.objects.filter(club=club).values_list("key", flat=True))


def run(name, *args):
    call_command(name, *args, stdout=StringIO())


def test_seed_starting_equipment_records_plain_run(club):
    run("seed_starting_equipment", "--club", club.slug)
    assert keys(club) == {"starting_equipment"}


def test_seed_starting_equipment_force_records_both_keys(club):
    run("seed_starting_equipment", "--club", club.slug, "--force")
    assert keys(club) == {"starting_equipment", "starting_choice_groups"}


def test_seed_starting_equipment_records_when_skipping(club):
    run("seed_starting_equipment", "--club", club.slug)
    ClubCatchUp.objects.filter(club=club).delete()
    run("seed_starting_equipment", "--club", club.slug)
    assert keys(club) == {"starting_equipment"}


def test_seed_starting_equipment_name_records_nothing(club):
    run("seed_starting_equipment", "--club", club.slug, "--name", "My Template")
    assert keys(club) == set()


def test_seed_starting_equipment_error_records_nothing(club, monkeypatch):
    def boom(*args, **kwargs):
        raise StartingEquipmentSeedError("boom")

    monkeypatch.setattr(seed_starting_equipment, "seed_default_starting_equipment", boom)
    with pytest.raises(CommandError):
        run("seed_starting_equipment", "--club", club.slug)
    assert keys(club) == set()


def test_seed_coin_bags(club, other_club):
    run("seed_coin_bags", "--club", club.slug)
    assert keys(club) == set()
    run("seed_coin_bags", "--club", club.slug, "--apply")
    assert keys(club) == {"coin_bags"}
    assert keys(other_club) == set()
    run("seed_coin_bags", "--all", "--apply")
    assert keys(other_club) == {"coin_bags"}


def test_seed_rules_edition_templates(club, other_club):
    run("seed_rules_edition_templates", "--club", club.slug)
    assert keys(club) == set()
    run("seed_rules_edition_templates", "--club", club.slug, "--apply")
    assert keys(club) == {"rules_edition_templates"}
    assert keys(other_club) == set()
    run("seed_rules_edition_templates", "--all", "--apply")
    assert keys(other_club) == {"rules_edition_templates"}


def test_seed_rules_edition_templates_failed_club_records_nothing(club, other_club, monkeypatch):
    def fake(c):
        if c.pk == club.pk:
            raise StartingEquipmentSeedError("boom")
        return real_catch_up_club(c)

    monkeypatch.setattr(seed_rules_edition_templates, "catch_up_club", fake)
    run("seed_rules_edition_templates", "--all", "--apply")
    assert keys(club) == set()
    assert keys(other_club) == {"rules_edition_templates"}


def test_seed_gold_options(club, other_club):
    seed_default_starting_equipment(club)
    run("seed_gold_options", "--club", club.slug)
    assert keys(club) == set()
    run("seed_gold_options", "--club", club.slug, "--apply")
    assert keys(club) == {"gold_options"}


def test_seed_gold_options_all_skips_unseeded_club(club, other_club):
    seed_default_starting_equipment(club)
    run("seed_gold_options", "--all", "--apply")
    assert keys(club) == {"gold_options"}
    assert keys(other_club) == set()
