"""Seed the SRD 5.2.1 spells into a club.

Adds each missing spell (edition 2024, marked SRD) with its text and its classes. It fills
blank fields only on SRD rows that the club did not edit. It never overwrites a club's value.
It links classes by name, in any case, for the same edition or both editions.
"""

from dataclasses import dataclass, field

from django.db import transaction

from character_options.editions import clash_q, edition_q
from character_options.models import CharacterClass
from spells.models import Spell
from spells.srd import load_srd_spells

EDITION = "2024"
FILLED_FIELDS = (
    "school",
    "casting_time",
    "range",
    "material",
    "duration",
    "attack",
    "save_ability",
    "damage_dice",
    "damage_type",
    "description",
    "scaling_by",
    "scaling_text",
    "scaling_table",
)
MODEL_FIELDS = (
    "level",
    "verbal",
    "somatic",
    "concentration",
    "ritual",
    *FILLED_FIELDS,
)


@dataclass
class SpellSeedReport:
    """What a spell seed run did."""

    added: int = 0
    filled: int = 0
    linked: int = 0
    kept_edited: list = field(default_factory=list)
    skipped: list = field(default_factory=list)
    conflicts: list = field(default_factory=list)
    lines: list = field(default_factory=list)


def _class_ids(club):
    ids = {}
    classes = CharacterClass.objects.for_club(club).filter(edition_q(EDITION)).order_by("pk")
    for cls in classes:
        key = cls.name.lower()
        if key not in ids or cls.edition == EDITION:
            ids[key] = cls.pk
    return ids


def seed_srd_spells(club, apply=True) -> SpellSeedReport:
    """Add the SRD 5.2.1 spells to ``club``. Roll back when ``apply`` is false."""
    report = SpellSeedReport()
    data = load_srd_spells()
    class_ids = _class_ids(club)
    missing_classes = set()
    with transaction.atomic():
        existing = {
            spell.name.lower(): spell
            for spell in Spell.objects.for_club(club).filter(clash_q(EDITION))
        }
        through = Spell.classes.through
        linked_spells = set(
            through.objects.filter(spell__in=[s.pk for s in existing.values()]).values_list(
                "spell_id", flat=True
            )
        )
        new_rows = []
        new_links = []
        changed = []
        for position, item in enumerate(data):
            wanted = []
            for name in item["classes"]:
                pk = class_ids.get(name.lower())
                if pk is None:
                    missing_classes.add(name)
                else:
                    wanted.append(pk)
            row = existing.get(item["name"].lower())
            if row is None:
                spell = Spell(
                    club=club,
                    name=item["name"],
                    edition=EDITION,
                    is_srd=True,
                    sort_order=position * 10,
                    **{key: item[key] for key in MODEL_FIELDS},
                )
                new_rows.append((spell, wanted))
                continue
            if not row.is_srd:
                report.skipped.append(row.name)
                continue
            if row.srd_edited:
                report.kept_edited.append(row.name)
                continue
            touched = False
            for key in FILLED_FIELDS:
                if not getattr(row, key) and item[key]:
                    setattr(row, key, item[key])
                    touched = True
            if touched:
                changed.append(row)
            if wanted and row.pk not in linked_spells:
                new_links.extend(through(spell_id=row.pk, characterclass_id=pk) for pk in wanted)
                report.linked += 1
        if new_rows:
            Spell.objects.bulk_create([spell for spell, _ in new_rows])
            created = {
                spell.name.lower(): spell.pk
                for spell in Spell.objects.for_club(club).filter(
                    name__in=[s.name for s, _ in new_rows], edition=EDITION
                )
            }
            for spell, wanted in new_rows:
                new_links.extend(
                    through(spell_id=created[spell.name.lower()], characterclass_id=pk)
                    for pk in wanted
                )
            report.added = len(new_rows)
            report.linked += sum(1 for _, wanted in new_rows if wanted)
        if changed:
            Spell.objects.bulk_update(changed, FILLED_FIELDS)
            report.filled = len(changed)
        if new_links:
            through.objects.bulk_create(new_links, ignore_conflicts=True)
        if missing_classes:
            report.lines.append("No matching class: " + ", ".join(sorted(missing_classes)))
        if not apply:
            transaction.set_rollback(True)
    return report
