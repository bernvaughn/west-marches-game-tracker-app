"""Seed the SRD 5.2.1 spells into a club.

Adds each missing spell (edition 2024, marked SRD) with its text and its classes. It fills
blank fields only on SRD rows that the club did not edit. It never overwrites a club's value.
It links classes by name, in any case, for the same edition or both editions.
"""

from dataclasses import dataclass, field

from django.db import transaction

from character_options import rules
from character_options.editions import BOTH, clash_q, edition_q
from character_options.models import CharacterClass, FeatureOption, OptionFeature
from character_options.srd import iter_srd_modules, module_edition
from spells.models import FeatureSpell, Spell
from spells.srd import load_srd_spells
from spells.srd.feature_grants import FEATURE_GRANTS

EDITION = "2024"
_OLD_CIRCLE_TEXT = (
    "After a Long Rest, choose arid, polar, temperate or tropical land. You "
    "have the matching Circle spells prepared for your Druid level."
)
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


@dataclass
class FeatureSpellSeedReport:
    """What a feature spell seed run did."""

    added: int = 0
    kept_slots: int = 0
    filled_choices: int = 0
    lines: list = field(default_factory=list)


# Subclass features that an earlier release seeded without their options.
CHOICE_BACKFILL = (("Circle of the Land", "Circle of the Land Spells"),)


def _match_option(options, feature_pk, option_name):
    """Find an option by exact name, then by the name with or without a trailing " Land", 
    or by the short name without " Land". """
    key = option_name.lower()
    option = options.get((feature_pk, key))
    if option is None:
        if key.endswith(" land"):
            option = options.get((feature_pk, key[: -len(" land")]))
        elif key.endswith("land"):
            option = options.get((feature_pk, key[: -len("land")]))
        else:
            option = options.get((feature_pk, key + " land"))
    return option


def _backfill_choices(club, report):
    """Give an unedited SRD feature with no options its choice and options."""
    for subclass_name, feature_name in CHOICE_BACKFILL:
        srd = _find_srd_feature(subclass_name, feature_name)
        if srd is None or not srd.options:
            continue
        rows = OptionFeature.objects.for_club(club).filter(
            is_srd=True,
            srd_edited=False,
            edition=EDITION,
            name__iexact=feature_name,
            subclass__name__iexact=subclass_name,
            choice_kind="",
        )
        for row in rows:
            if row.options.exists():
                continue
            fields = {
                "choice_kind": srd.choice_kind,
                "choice_count": srd.choice_count,
                "choice_count_kind": srd.choice_count_kind,
                "choice_from": list(srd.choice_from),
            }
            problems = rules.feature_field_errors({"name": row.name, "level": row.level, **fields})
            if problems:
                report.lines.append(
                    f"Choice not added: {feature_name} ({'; '.join(problems.values())})"
                )
                continue
            for name, value in fields.items():
                setattr(row, name, value)
            if row.description == _OLD_CIRCLE_TEXT:
                fields["description"] = row.description = srd.description
            row.save(update_fields=list(fields))
            FeatureOption.objects.bulk_create(
                FeatureOption(
                    feature=row, name=o.name, description=o.description, sort_order=j * 10
                )
                for j, o in enumerate(srd.options)
            )
            report.filled_choices += 1
            report.lines.append(f"Added the choice and options of {feature_name}")


def _find_srd_feature(subclass_name, feature_name):
    for module in iter_srd_modules():
        if module_edition(module) != EDITION:
            continue
        for cls in getattr(module, "CLASSES", ()):
            for sub in cls.subclasses:
                if sub.name == subclass_name:
                    for feature in sub.features:
                        if feature.name == feature_name:
                            return feature
    return None


def seed_srd_feature_spells(club, apply=True) -> FeatureSpellSeedReport:
    """Add the SRD 5.2.1 spell grants of species and subclass features to ``club``.

    A slot is one feature with no option, or one option. A slot that has any grant is left
    as the club has it. Roll back when ``apply`` is false.
    """
    report = FeatureSpellSeedReport()
    with transaction.atomic():
        _backfill_choices(club, report)
        spells = {}
        for spell in Spell.objects.for_club(club).filter(edition_q(EDITION)).order_by("pk"):
            key = spell.name.lower()
            if key not in spells or spell.edition == EDITION:
                spells[key] = spell
        features = OptionFeature.objects.for_club(club).filter(is_srd=True, edition=EDITION)
        features = features.select_related("species", "subclass")
        by_owner = {}
        for feature in features:
            owner = feature.species if feature.species_id else feature.subclass
            kind = "species" if feature.species_id else "subclass"
            if owner is None or owner.edition not in (BOTH, EDITION):
                continue
            by_owner[(kind, owner.name.lower(), feature.name.lower())] = feature
        options = {}
        for option in FeatureOption.objects.filter(feature__in=by_owner.values()):
            options[(option.feature_id, option.name.lower())] = option
        granted = set(
            FeatureSpell.objects.filter(feature__club=club).values_list("feature_id", "option_id")
        )
        new_rows = []
        for kind, owner_name, feature_name, option_name, grants in FEATURE_GRANTS:
            label = f"{owner_name} {feature_name}" + (f" ({option_name})" if option_name else "")
            feature = by_owner.get((kind, owner_name.lower(), feature_name.lower()))
            if feature is None:
                report.lines.append(f"No matching feature: {label}")
                continue
            option = None
            if option_name:
                option = _match_option(options, feature.pk, option_name)
                if option is None:
                    report.lines.append(f"No matching option: {label}")
                    continue
            slot = (feature.pk, option.pk if option else None)
            if slot in granted:
                report.kept_slots += 1
                continue
            for level, names in grants:
                for name in names:
                    spell = spells.get(name.lower())
                    if spell is None:
                        report.lines.append(f"No matching spell: {name} ({label})")
                    elif level < feature.level:
                        report.lines.append(f"Level below the feature: {name} ({label})")
                    else:
                        new_rows.append(
                            FeatureSpell(
                                feature=feature,
                                option=option,
                                spell=spell,
                                level=level,
                                always_prepared=True,
                            )
                        )
        if new_rows:
            FeatureSpell.objects.bulk_create(new_rows)
            report.added = len(new_rows)
        if not apply:
            transaction.set_rollback(True)
    return report
