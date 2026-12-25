"""The American spelling catch-up for the 2014 template description (U366)."""

from io import StringIO

import pytest
from django.core.management import call_command

from accounts.club_seeding import seed_new_club
from core.catch_up import KEYS
from core.models import ClubCatchUp
from starting_equipment.management.commands.fix_american_spelling import (
    OLD_DEFAULT_DESCRIPTIONS,
)
from starting_equipment.management.commands.fix_srd_prices_and_2014_kits import (
    OLD_LEGACY_TEMPLATE_DESCRIPTION,
)
from starting_equipment.models import StartingEquipmentTemplate
from starting_equipment.seeding import LEGACY_TEMPLATE_DESCRIPTION, LEGACY_TEMPLATE_NAME

pytestmark = pytest.mark.story("U366")


def _run(club, *flags):
    out = StringIO()
    call_command("fix_american_spelling", "--club", club.slug, *flags, stdout=out)
    return out.getvalue()


def _description(club):
    return StartingEquipmentTemplate.objects.get(club=club, name=LEGACY_TEMPLATE_NAME).description


def _set(club, text):
    StartingEquipmentTemplate.objects.filter(club=club, name=LEGACY_TEMPLATE_NAME).update(
        description=text
    )


@pytest.fixture
def seeded(club):
    seed_new_club(club)
    return club


def test_new_club_gets_american_spelling(seeded):
    assert "armor" in _description(seeded)
    assert "armour" not in _description(seeded)
    assert _description(seeded) == LEGACY_TEMPLATE_DESCRIPTION


def test_old_defaults_have_british_spelling():
    assert all("armour" in text for text in OLD_DEFAULT_DESCRIPTIONS)
    assert OLD_DEFAULT_DESCRIPTIONS[0] == OLD_LEGACY_TEMPLATE_DESCRIPTION


@pytest.mark.django_db
@pytest.mark.parametrize("index", [0, 1])
def test_apply_changes_each_old_default(seeded, index):
    _set(seeded, OLD_DEFAULT_DESCRIPTIONS[index])
    out = _run(seeded, "--apply")
    assert _description(seeded) == LEGACY_TEMPLATE_DESCRIPTION
    assert "updated" in out


@pytest.mark.django_db
def test_edited_text_is_kept(seeded):
    _set(seeded, "Our own armour kits.")
    out = _run(seeded, "--apply")
    assert _description(seeded) == "Our own armour kits."
    assert "kept (club edit)" in out


@pytest.mark.django_db
def test_already_new_text_is_stable(seeded):
    out = _run(seeded, "--apply")
    assert _description(seeded) == LEGACY_TEMPLATE_DESCRIPTION
    assert "already done" in out


@pytest.mark.django_db
def test_dry_run_writes_nothing(seeded):
    _set(seeded, OLD_DEFAULT_DESCRIPTIONS[1])
    _run(seeded)
    assert _description(seeded) == OLD_DEFAULT_DESCRIPTIONS[1]
    assert not ClubCatchUp.objects.filter(club=seeded, key="american_spelling_2014_kit").exists()


@pytest.mark.django_db
def test_apply_records_the_catch_up(seeded):
    _run(seeded, "--apply")
    assert ClubCatchUp.objects.filter(club=seeded, key="american_spelling_2014_kit").exists()


@pytest.mark.django_db
def test_older_command_still_writes_the_new_text(seeded):
    _set(seeded, OLD_LEGACY_TEMPLATE_DESCRIPTION)
    call_command(
        "fix_srd_prices_and_2014_kits", "--club", seeded.slug, "--apply", stdout=StringIO()
    )
    assert _description(seeded) == LEGACY_TEMPLATE_DESCRIPTION


def test_catch_up_key_is_registered():
    assert "american_spelling_2014_kit" in KEYS
