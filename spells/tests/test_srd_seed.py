"""Tests for the SRD spell seeder, its command and its catch-up entry."""

import datetime
import io

import pytest
from django.core.management import call_command

from accounts.club_seeding import seed_new_club
from accounts.models import Club
from character_options.models import CharacterClass
from character_options.services import seed_default_options
from core.catch_up import missing_for
from core.models import ClubCatchUp
from spells.models import Spell
from spells.srd_seed import seed_srd_spells

pytestmark = [pytest.mark.django_db, pytest.mark.story("U750")]


@pytest.fixture
def seeded(club):
    seed_default_options(club)
    return club


def _classes(spell):
    return sorted(spell.classes.values_list("name", flat=True))


def test_seed_adds_every_spell_with_its_classes(seeded):
    report = seed_srd_spells(seeded)
    spells = Spell.objects.for_club(seeded)
    assert spells.count() == report.added == 339
    assert spells.filter(is_srd=True, edition="2024", srd_edited=False).count() == 339
    fireball = spells.get(name="Fireball")
    assert _classes(fireball) == ["Sorcerer", "Wizard"]
    assert fireball.damage_dice == "8d6"
    assert fireball.scaling_table["rows"][0] == {"level": 4, "values": ["9d6"]}
    assert not spells.filter(classes=None).exists()
    assert report.lines == []


def test_rerun_adds_nothing(seeded):
    seed_srd_spells(seeded)
    report = seed_srd_spells(seeded)
    assert (report.added, report.filled, report.linked) == (0, 0, 0)
    assert Spell.objects.for_club(seeded).count() == 339
    through = Spell.classes.through
    assert through.objects.filter(spell__club=seeded).count() == len(
        {(s.pk, c) for s in Spell.objects.for_club(seeded) for c in s.classes.values_list("pk")}
    )


def test_edited_spell_is_kept_and_blank_fields_fill(seeded):
    seed_srd_spells(seeded)
    Spell.objects.filter(name="Fireball").update(srd_edited=True, description="Mine")
    Spell.objects.filter(name="Fire Bolt").update(description="", damage_dice="", range="")
    Spell.objects.filter(name="Fire Bolt").first().classes.clear()
    report = seed_srd_spells(seeded)
    assert report.kept_edited == ["Fireball"]
    assert Spell.objects.get(club=seeded, name="Fireball").description == "Mine"
    bolt = Spell.objects.get(club=seeded, name="Fire Bolt")
    assert (bolt.damage_dice, bolt.range) == ("1d10", "120 feet")
    assert bolt.description.startswith("You hurl a mote of fire")
    assert _classes(bolt) == ["Sorcerer", "Wizard"]
    assert (report.filled, report.linked) == (1, 1)


def test_unedited_value_is_never_overwritten(seeded):
    seed_srd_spells(seeded)
    Spell.objects.filter(name="Fire Bolt").update(range="Far")
    seed_srd_spells(seeded)
    assert Spell.objects.get(club=seeded, name="Fire Bolt").range == "Far"


def test_clubs_own_spell_of_the_same_name_stays(seeded):
    own = Spell.objects.create(club=seeded, name="fireball", level=3, description="Own")
    report = seed_srd_spells(seeded)
    assert report.skipped == ["fireball"]
    assert report.added == 338
    own.refresh_from_db()
    assert (own.description, own.is_srd, own.classes.count()) == ("Own", False, 0)
    assert Spell.objects.for_club(seeded).count() == 339


def test_archived_srd_spell_is_not_added_twice(seeded):
    seed_srd_spells(seeded)
    Spell.objects.filter(name="Wish").update(is_active=False)
    assert seed_srd_spells(seeded).added == 0
    assert Spell.objects.for_club(seeded).count() == 339


def test_classes_are_matched_by_name_in_any_case(seeded):
    CharacterClass.objects.for_club(seeded).filter(name="Wizard").update(name="WIZARD")
    CharacterClass.objects.for_club(seeded).filter(name="Bard").delete()
    report = seed_srd_spells(seeded)
    assert _classes(Spell.objects.get(club=seeded, name="Fireball")) == ["Sorcerer", "WIZARD"]
    assert report.lines == ["No matching class: Bard"]


def test_other_clubs_are_untouched(seeded, other_club):
    seed_default_options(other_club)
    seed_srd_spells(seeded)
    assert Spell.objects.for_club(other_club).count() == 0
    seed_srd_spells(other_club)
    assert Spell.objects.for_club(other_club).count() == 339


def test_dry_run_writes_nothing(seeded):
    report = seed_srd_spells(seeded, apply=False)
    assert report.added == 339
    assert not Spell.objects.for_club(seeded).exists()
    assert not Spell.classes.through.objects.exists()


def test_every_spell_is_seeded_in_a_flat_number_of_queries(seeded, django_assert_max_num_queries):
    with django_assert_max_num_queries(12):
        seed_srd_spells(seeded)


def test_new_club_gets_the_spells(club):
    result = seed_new_club(club)
    assert result["srd_spells"].added == 339
    assert Spell.objects.for_club(club).count() == 339


def test_command_dry_run_then_apply_records_the_catch_up(seeded):
    Club.objects.filter(pk=seeded.pk).update(
        created=datetime.datetime(2026, 1, 1, tzinfo=datetime.UTC)
    )
    seeded.refresh_from_db()
    out = io.StringIO()
    call_command("seed_srd_spells", club=seeded.slug, stdout=out)
    assert "DRY RUN" in out.getvalue() and "Added spells: 339" in out.getvalue()
    assert not Spell.objects.for_club(seeded).exists()
    assert "srd_spells" in [e.key for e in missing_for(seeded)]
    call_command("seed_srd_spells", club=seeded.slug, apply=True, stdout=out)
    assert Spell.objects.for_club(seeded).count() == 339
    assert ClubCatchUp.objects.filter(club=seeded, key="srd_spells").exists()
    assert "srd_spells" not in [e.key for e in missing_for(seeded)]
    again = io.StringIO()
    call_command("seed_srd_spells", all=True, apply=True, stdout=again)
    assert "Added spells: 0" in again.getvalue()
