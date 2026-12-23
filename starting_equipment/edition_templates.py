"""Move a club that was seeded the old way to the two edition templates.

Old clubs hold one template, "2024 D&D Default", that carries the 2014 style kits
and the old seeded description. `catch_up_club` renames it to "2014 D&D Default",
makes it inactive, adds a real "2024 D&D Default" and copies custom entries across.
Later runs only add missing 2024 entries. Nothing an admin wrote is edited or deleted.
"""

from dataclasses import dataclass, field

from django.db import transaction

from accounts.models import Club
from character_options.models import Background, CharacterClass
from starting_equipment.kits_2024_backgrounds import BACKGROUND_EQUIPMENT_2024
from starting_equipment.kits_2024_classes import CLASS_EQUIPMENT_2024
from starting_equipment.models import (
    MagicItemStartingOption,
    StartingEquipmentBackgroundEntry,
    StartingEquipmentBackgroundLine,
    StartingEquipmentClassEntry,
    StartingEquipmentClassLine,
    StartingEquipmentTemplate,
)
from starting_equipment.seeding import (
    DEFAULT_TEMPLATE_DESCRIPTION,
    DEFAULT_TEMPLATE_NAME,
    LEGACY_TEMPLATE_DESCRIPTION,
    LEGACY_TEMPLATE_NAME,
    OLD_DEFAULT_TEMPLATE_DESCRIPTION,
    SeedSummary,
    ensure_seed_items,
    seed_template_contents,
)


@dataclass
class EditionTemplateReport:
    """What `catch_up_club` did (or skipped) for one club."""

    status: str  # "renamed" | "updated" | "skipped"
    reason: str = ""
    summary: SeedSummary = field(default_factory=SeedSummary)
    copied: list[str] = field(default_factory=list)
    magic_options_copied: int = 0
    new_template_active: bool = False
    missing_options: list[str] = field(default_factory=list)


def _skip(reason: str) -> EditionTemplateReport:
    return EditionTemplateReport(status="skipped", reason=reason)


def _missing_options(club: Club) -> list[str]:
    """Default classes and backgrounds this club does not have (they are skipped)."""
    have_classes = set(CharacterClass.objects.for_club(club).values_list("name", flat=True))
    have_bgs = set(Background.objects.for_club(club).values_list("name", flat=True))
    return [n for n in CLASS_EQUIPMENT_2024 if n not in have_classes] + [
        n for n in BACKGROUND_EQUIPMENT_2024 if n not in have_bgs
    ]


def _seed_2024(template, club, report: EditionTemplateReport) -> None:
    """Add the 2024 data, skipping default classes or backgrounds the club lacks."""
    missing = _missing_options(club)
    report.missing_options = missing
    class_data = {k: v for k, v in CLASS_EQUIPMENT_2024.items() if k not in missing}
    bg_data = {k: v for k, v in BACKGROUND_EQUIPMENT_2024.items() if k not in missing}
    seed_template_contents(
        template, class_data=class_data, background_data=bg_data, summary=report.summary
    )


def _copy_custom_entries(old, new, report: EditionTemplateReport) -> None:
    """Copy entries of classes and backgrounds that have no 2024 kit, unchanged."""
    class_entries = (
        StartingEquipmentClassEntry.objects.filter(template=old)
        .exclude(class_option__name__in=CLASS_EQUIPMENT_2024)
        .select_related("class_option")
        .order_by("id")
    )
    for entry in class_entries:
        lines = list(StartingEquipmentClassLine.objects.filter(class_entry=entry).order_by("id"))
        copy = StartingEquipmentClassEntry.objects.create(
            template=new,
            class_option=entry.class_option,
            min_level=entry.min_level,
            max_level=entry.max_level,
            coins_cp=entry.coins_cp,
            gold_option_cp=entry.gold_option_cp,
        )
        StartingEquipmentClassLine.objects.bulk_create(
            StartingEquipmentClassLine(
                class_entry=copy,
                item_id=ln.item_id,
                quantity=ln.quantity,
                is_choice=ln.is_choice,
                choice_group=ln.choice_group,
                choice_option=ln.choice_option,
                coins_cp=ln.coins_cp,
            )
            for ln in lines
        )
        report.copied.append(f"class {entry.class_option.name}")

    bg_entries = (
        StartingEquipmentBackgroundEntry.objects.filter(template=old)
        .exclude(background_option__name__in=BACKGROUND_EQUIPMENT_2024)
        .select_related("background_option")
        .order_by("id")
    )
    for entry in bg_entries:
        lines = list(
            StartingEquipmentBackgroundLine.objects.filter(background_entry=entry).order_by("id")
        )
        copy = StartingEquipmentBackgroundEntry.objects.create(
            template=new,
            background_option=entry.background_option,
            coins_cp=entry.coins_cp,
            gold_option_cp=entry.gold_option_cp,
        )
        StartingEquipmentBackgroundLine.objects.bulk_create(
            StartingEquipmentBackgroundLine(
                background_entry=copy,
                item_id=ln.item_id,
                quantity=ln.quantity,
                is_choice=ln.is_choice,
                choice_group=ln.choice_group,
                choice_option=ln.choice_option,
                coins_cp=ln.coins_cp,
            )
            for ln in lines
        )
        report.copied.append(f"background {entry.background_option.name}")

    for opt in MagicItemStartingOption.objects.filter(template=old).order_by("id"):
        MagicItemStartingOption.objects.create(
            template=new,
            item_id=opt.item_id,
            max_per_character=opt.max_per_character,
            notes=opt.notes,
        )
        report.magic_options_copied += 1


def catch_up_club(club: Club) -> EditionTemplateReport:
    """Bring one club to the two-template layout. Call inside a transaction."""
    templates = {
        t.name: t for t in StartingEquipmentTemplate.objects.filter(club=club).order_by("id")
    }
    legacy = templates.get(LEGACY_TEMPLATE_NAME)
    current = templates.get(DEFAULT_TEMPLATE_NAME)

    if current is None:
        return _skip(f'no "{DEFAULT_TEMPLATE_NAME}" template')

    if legacy is None:
        if current.description != OLD_DEFAULT_TEMPLATE_DESCRIPTION:
            return _skip(f'"{DEFAULT_TEMPLATE_NAME}" has an edited description')
        return _rename_run(club, current)

    if current.description == OLD_DEFAULT_TEMPLATE_DESCRIPTION:
        return _skip(f'"{DEFAULT_TEMPLATE_NAME}" still has the old description')

    with transaction.atomic():
        ensure_seed_items(club)
        report = EditionTemplateReport(status="updated")
        _seed_2024(current, club, report)
    return report


def _rename_run(club: Club, old: StartingEquipmentTemplate) -> EditionTemplateReport:
    ensure_seed_items(club)
    was_active = old.is_active
    other_active = (
        StartingEquipmentTemplate.objects.filter(club=club, is_active=True)
        .exclude(pk=old.pk)
        .exists()
    )
    old.name = LEGACY_TEMPLATE_NAME
    old.description = LEGACY_TEMPLATE_DESCRIPTION
    old.is_active = False
    old.save(update_fields=["name", "description", "is_active"])

    # The 2024 template is active unless an admin's own template holds the switch.
    active = was_active or not other_active
    new = StartingEquipmentTemplate.objects.create(
        club=club,
        name=DEFAULT_TEMPLATE_NAME,
        description=DEFAULT_TEMPLATE_DESCRIPTION,
        is_active=active,
    )
    report = EditionTemplateReport(status="renamed", new_template_active=active)
    report.summary.template_created = True
    _seed_2024(new, club, report)
    _copy_custom_entries(old, new, report)
    return report
