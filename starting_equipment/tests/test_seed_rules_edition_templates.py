"""Tests for the 2024/2014 starting equipment templates and the catch-up command."""

from io import StringIO

import pytest
from django.core.management import call_command

from accounts.models import Club
from character_options.models import CharacterClass
from items.models import Item
from starting_equipment.kits_2024_classes import CLASS_EQUIPMENT_2024
from starting_equipment.models import (
    MagicEntitlement,
    MagicItemStartingOption,
    StartingEquipmentBackgroundEntry,
    StartingEquipmentClassEntry,
    StartingEquipmentClassLine,
    StartingEquipmentLevelCoins,
    StartingEquipmentTemplate,
)
from starting_equipment.seeding import (
    BACKGROUND_EQUIPMENT,
    CLASS_EQUIPMENT,
    DEFAULT_TEMPLATE_DESCRIPTION,
    DEFAULT_TEMPLATE_NAME,
    LEGACY_TEMPLATE_DESCRIPTION,
    LEGACY_TEMPLATE_NAME,
    OLD_DEFAULT_TEMPLATE_DESCRIPTION,
    seed_default_starting_equipment,
)

pytestmark = [pytest.mark.django_db, pytest.mark.story("U366")]


def _row_counts():
    return {
        model.__name__: model.objects.count()
        for model in (
            StartingEquipmentTemplate,
            StartingEquipmentClassEntry,
            StartingEquipmentBackgroundEntry,
            StartingEquipmentClassLine,
            StartingEquipmentLevelCoins,
            MagicEntitlement,
            MagicItemStartingOption,
        )
    }


def _run(*args):
    out = StringIO()
    call_command("seed_rules_edition_templates", *args, stdout=out)
    return out.getvalue()


@pytest.fixture
def old_club(club):
    """A club seeded the old way: one "2024 D&D Default" with 2014 kits and the old text."""
    seed_default_starting_equipment(club, name=LEGACY_TEMPLATE_NAME)
    template = StartingEquipmentTemplate.objects.get(club=club, name=LEGACY_TEMPLATE_NAME)
    template.name = DEFAULT_TEMPLATE_NAME
    template.description = OLD_DEFAULT_TEMPLATE_DESCRIPTION
    template.is_active = True
    template.save()
    return club


@pytest.fixture
def pugilist(old_club):
    option = CharacterClass.objects.create(club=old_club, name="Pugilist")
    template = StartingEquipmentTemplate.objects.get(club=old_club, name=DEFAULT_TEMPLATE_NAME)
    entry = StartingEquipmentClassEntry.objects.create(
        template=template, class_option=option, min_level=1, max_level=20, coins_cp=777
    )
    sword = Item.objects.get(club=old_club, name="Longsword")
    shield = Item.objects.get(club=old_club, name="Shield")
    StartingEquipmentClassLine.objects.create(class_entry=entry, item=sword, quantity=1)
    StartingEquipmentClassLine.objects.create(
        class_entry=entry, item=shield, quantity=2, is_choice=True, choice_group="g"
    )
    return entry


def test_new_club_has_both_templates(club):
    summary = seed_default_starting_equipment(club)
    assert summary.template_created and summary.legacy_template_created
    new = StartingEquipmentTemplate.objects.get(club=club, name=DEFAULT_TEMPLATE_NAME)
    old = StartingEquipmentTemplate.objects.get(club=club, name=LEGACY_TEMPLATE_NAME)
    assert (new.is_active, old.is_active) == (True, False)
    assert new.description == DEFAULT_TEMPLATE_DESCRIPTION
    assert old.description == LEGACY_TEMPLATE_DESCRIPTION
    fighter_new = StartingEquipmentClassEntry.objects.get(
        template=new, class_option__name="Fighter"
    )
    fighter_old = StartingEquipmentClassEntry.objects.get(
        template=old, class_option__name="Fighter"
    )
    assert fighter_new.coins_cp == CLASS_EQUIPMENT_2024["Fighter"]["coins_cp"]
    assert fighter_old.coins_cp == CLASS_EQUIPMENT["Fighter"]["coins_cp"]
    for tpl in (new, old):
        assert StartingEquipmentLevelCoins.objects.filter(template=tpl).count() == 19
    assert (
        MagicEntitlement.objects.filter(template=new).count()
        == MagicEntitlement.objects.filter(template=old).count()
        > 0
    )
    assert StartingEquipmentBackgroundEntry.objects.filter(template=old).count() == len(
        BACKGROUND_EQUIPMENT
    )


def test_description_names_backgrounds_without_kit():
    for name in ("Artisan", "Wayfarer", "Sailor"):
        assert name in DEFAULT_TEMPLATE_DESCRIPTION
    assert "SRD 5.2.1" in DEFAULT_TEMPLATE_DESCRIPTION


def test_dry_run_writes_nothing(old_club, pugilist):
    before = _row_counts()
    out = _run("--club", old_club.slug)
    assert "Dry run, nothing written" in out
    assert _row_counts() == before
    assert StartingEquipmentTemplate.objects.filter(
        club=old_club, name=DEFAULT_TEMPLATE_NAME, description=OLD_DEFAULT_TEMPLATE_DESCRIPTION
    ).exists()
    assert not StartingEquipmentTemplate.objects.filter(name=LEGACY_TEMPLATE_NAME).exists()


def test_apply_renames_adds_and_copies(old_club, pugilist):
    old = StartingEquipmentTemplate.objects.get(club=old_club, name=DEFAULT_TEMPLATE_NAME)
    sword = Item.objects.get(club=old_club, name="Longsword")
    MagicItemStartingOption.objects.create(template=old, item=sword, max_per_character=2)

    out = _run("--club", old_club.slug, "--apply")
    assert "Applied" in out and "Pugilist" in out

    legacy = StartingEquipmentTemplate.objects.get(pk=old.pk)
    assert legacy.name == LEGACY_TEMPLATE_NAME
    assert legacy.description == LEGACY_TEMPLATE_DESCRIPTION
    assert legacy.is_active is False
    new = StartingEquipmentTemplate.objects.get(club=old_club, name=DEFAULT_TEMPLATE_NAME)
    assert new.is_active is True
    assert new.description == DEFAULT_TEMPLATE_DESCRIPTION

    fighter = StartingEquipmentClassEntry.objects.get(template=new, class_option__name="Fighter")
    assert fighter.coins_cp == CLASS_EQUIPMENT_2024["Fighter"]["coins_cp"]
    assert StartingEquipmentLevelCoins.objects.filter(template=new).count() == 19
    assert MagicEntitlement.objects.filter(template=new).exists()

    copy = StartingEquipmentClassEntry.objects.get(template=new, class_option__name="Pugilist")
    assert copy.pk != pugilist.pk
    assert copy.coins_cp == 777
    assert [
        (ln.item.name, ln.quantity, ln.is_choice, ln.choice_group)
        for ln in copy.lines.order_by("id")
    ] == [("Longsword", 1, False, ""), ("Shield", 2, True, "g")]
    # The old entry is untouched.
    pugilist.refresh_from_db()
    assert pugilist.template_id == old.pk
    assert pugilist.lines.count() == 2
    # Magic options are copied.
    assert MagicItemStartingOption.objects.get(template=new).max_per_character == 2
    assert MagicItemStartingOption.objects.filter(template=old).count() == 1


def test_second_apply_changes_nothing(old_club, pugilist):
    _run("--club", old_club.slug, "--apply")
    before = _row_counts()
    out = _run("--all", "--apply")
    assert "skipped" not in out or "still has" not in out
    assert _row_counts() == before


def test_later_run_restores_missing_entry_but_not_activation(old_club):
    _run("--club", old_club.slug, "--apply")
    new = StartingEquipmentTemplate.objects.get(club=old_club, name=DEFAULT_TEMPLATE_NAME)
    legacy = StartingEquipmentTemplate.objects.get(club=old_club, name=LEGACY_TEMPLATE_NAME)
    StartingEquipmentClassEntry.objects.filter(template=new, class_option__name="Wizard").delete()
    changed = StartingEquipmentClassEntry.objects.get(template=new, class_option__name="Fighter")
    changed.coins_cp = 1
    changed.save()
    legacy.is_active, new.is_active = True, False
    legacy.save()
    new.save()

    _run("--club", old_club.slug, "--apply")

    assert StartingEquipmentClassEntry.objects.filter(
        template=new, class_option__name="Wizard"
    ).exists()
    changed.refresh_from_db()
    assert changed.coins_cp == 1
    legacy.refresh_from_db()
    new.refresh_from_db()
    assert (legacy.is_active, new.is_active) == (True, False)


def test_edited_description_is_skipped(old_club):
    template = StartingEquipmentTemplate.objects.get(club=old_club, name=DEFAULT_TEMPLATE_NAME)
    template.description = "Our house kits."
    template.save()
    before = _row_counts()
    out = _run("--club", old_club.slug, "--apply")
    assert "skipped" in out
    assert _row_counts() == before
    template.refresh_from_db()
    assert template.name == DEFAULT_TEMPLATE_NAME and template.is_active


def test_custom_active_template_stays_active(old_club):
    old = StartingEquipmentTemplate.objects.get(club=old_club, name=DEFAULT_TEMPLATE_NAME)
    old.is_active = False
    old.save()
    custom = StartingEquipmentTemplate.objects.create(
        club=old_club, name="Low Magic", is_active=True
    )
    _run("--club", old_club.slug, "--apply")
    custom.refresh_from_db()
    assert custom.is_active is True
    new = StartingEquipmentTemplate.objects.get(club=old_club, name=DEFAULT_TEMPLATE_NAME)
    assert new.is_active is False
    assert StartingEquipmentTemplate.objects.filter(club=old_club, is_active=True).count() == 1


def test_club_without_template_is_skipped(club):
    out = _run("--club", club.slug, "--apply")
    assert "skipped" in out
    assert StartingEquipmentTemplate.objects.count() == 0


def test_seed_starting_equipment_adds_no_template_to_old_club(old_club):
    before = StartingEquipmentTemplate.objects.count()
    call_command("seed_starting_equipment", "--club", old_club.slug, stdout=StringIO())
    assert StartingEquipmentTemplate.objects.count() == before


def test_seed_starting_equipment_adds_no_template_to_migrated_club(old_club):
    _run("--club", old_club.slug, "--apply")
    before = _row_counts()
    call_command("seed_starting_equipment", "--club", old_club.slug, stdout=StringIO())
    assert _row_counts() == before


def test_command_requires_club_or_all():
    with pytest.raises(Exception, match="one of the arguments"):
        call_command("seed_rules_edition_templates")


def test_unknown_club_errors():
    from django.core.management.base import CommandError

    with pytest.raises(CommandError):
        call_command("seed_rules_edition_templates", "--club", "nope")
    assert Club.objects.filter(slug="nope").count() == 0
