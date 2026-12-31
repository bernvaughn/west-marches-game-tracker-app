"""Seed SRD features, subclasses and feats into a club.

Matches the club's class, species and background by name (ignoring case,
archived rows included). It adds missing entries and fills existing rows as described
below. It sets `first` on SRD Core Traits whose class role is `any`. It creates
missing species listed in `CATCH_UP_SPECIES`.

Each item has an edition (see `character_options.srd`). Items of an edition outside
`SEEDED_EDITIONS` are skipped. Subclasses, feats and features match by name within
their own edition, and an item for both editions matches any edition.

It also fills the five number fields (uses, recharge, level table) on an `is_srd` feature
of the same edition when all five are blank. On unedited SRD class pools, it also
fills a blank pool key and enables table uses when the existing table matches the SRD.
For unedited SRD rows of the same edition, it upgrades the old `long` recharge to
`short_one` where the SRD now uses that rule.
It fills blank Weapon Mastery choices on unedited SRD features of the same edition.
It fills tool proficiencies (`grants_tools` or a `tool` choice) on unedited SRD features of
the same edition that hold no tool grant and no choice.

It sets a fixed Eldritch Invocations count to the level table on an unedited SRD row that still
holds the old seeded count (see `PREVIOUS_SRD_CHOICE`).

It fills `effects` the same way on an `is_srd` feature, option or feat of the same edition
when its list is empty, or when it holds the SRD list without its armor training (the list
an earlier release seeded). We also protect options edited before the flag existed
with a changed description or an effects list that is not an earlier SRD list. Each fill is
checked with
`effect_errors` first. A bad list is a conflict and writes nothing.

It fills a blank `hit_die` on a class with an SRD name (see `srd.hit_dice`). A die a club set
is never changed, and a class with another name is left blank.

It fills a blank `speed` on a species with an SRD name (see `srd.speeds`). A row tagged with
an edition gets that edition's speed; a "Both editions" row gets the club edition's speed. A
speed a club set is never changed, and a species with another name is left blank.

It fills an empty `sizes` list on a species with an SRD name (see `srd.sizes`) the same way. A
list a club set is never changed.

It fills the help text (`plain_line`, `rule_label`, `good_first_pick`, `recommended_pick`) on an
unedited SRD feat, subclass, feature or feature option of the same edition. A field is filled
only when it is blank, so a club's own text stays. These fields are not tracked by `srd_edited`.

It fills the usual height and weight range on a species with an SRD name (see
`srd.appearance`) when all four range fields are empty. A range a club set is never changed.

A hit die, speed, sizes or range fill skips an SRD class or species the club edited
(`srd_edited`). The
row goes in `kept_edited`, so a value the club cleared stays blank.
"""

from dataclasses import dataclass, field

from django.db import transaction

from character_options import class_roles, rules
from character_options.defaults import DEFAULT_SPECIES, SPECIES_SUMMARIES, SRD_SPECIES
from character_options.editions import BOTH, SEEDED_EDITIONS, club_edition, edition_q
from character_options.effects import effect_errors, normalize
from character_options.models import (
    Background,
    CharacterClass,
    Feat,
    FeatureOption,
    OptionFeature,
    Species,
    Subclass,
)
from character_options.srd import iter_srd_modules, module_edition, resolve_edition
from character_options.srd.appearance import appearance_for
from character_options.srd.hit_dice import hit_die_for
from character_options.srd.sizes import sizes_for
from character_options.srd.speeds import speed_for

# SRD species added to DEFAULT_SPECIES after clubs existed.
CATCH_UP_SPECIES = ("Goliath",)

NUMBER_FIELDS = ("uses_kind", "uses_count", "uses_ability", "recharge", "level_table")
PREVIOUS_SRD_RECHARGE = {"long"}


@dataclass
class SeedReport:
    """What a seed run added or skipped."""

    added: dict = field(
        default_factory=lambda: {"features": 0, "options": 0, "subclasses": 0, "feats": 0}
    )
    skipped: int = 0
    no_match: list = field(default_factory=list)
    conflicts: list = field(default_factory=list)
    lines: list = field(default_factory=list)
    marked_first: int = 0
    filled: int = 0
    marked_options: int = 0
    filled_effects: int = 0
    filled_help: int = 0
    filled_hit_dice: int = 0
    filled_speeds: int = 0
    filled_sizes: int = 0
    filled_appearance: int = 0
    created_species: list = field(default_factory=list)
    kept_edited: list = field(default_factory=list)

    @property
    def total_added(self):
        return sum(self.added.values())


def _numbers(srd):
    """Return the five number fields of a feature, ready for the model."""
    return {
        "uses_kind": srd.uses_kind,
        "uses_count": srd.uses_count,
        "uses_ability": srd.uses_ability,
        "recharge": srd.recharge,
        "level_table": dict(srd.level_table or {}),
    }


def _numbers_blank(obj):
    """True when all five number fields are blank (obj is a row or a dict)."""
    get = obj.get if isinstance(obj, dict) else lambda name: getattr(obj, name)
    return not any(get(name) for name in NUMBER_FIELDS)


def _fill_numbers(existing, srd, edition, fields, report, label):
    """Fill the five number fields on blank SRD rows of the same edition."""
    rows = [
        f
        for f in existing
        if f.name.lower() == srd.name.lower()
        and f.is_srd
        and f.edition == edition
        and not f.srd_edited
        and _numbers_blank(f)
    ]
    if _numbers_blank(fields) or not rows:
        report.skipped += 1
        return
    problems = rules.feature_field_errors(fields)
    if problems:
        reasons = "; ".join(problems.values())
        report.conflicts.append(f"{label} / {srd.name}: {reasons}")
        return
    numbers = _numbers(srd)
    for row in rows:
        for name, value in numbers.items():
            setattr(row, name, value)
        row.save(update_fields=list(NUMBER_FIELDS))
        report.filled += 1
        report.lines.append(f"  {label}: filled numbers for {srd.name}")


def _choice_fields(srd):
    return {
        "choice_kind": srd.choice_kind,
        "choice_count": srd.choice_count,
        "choice_count_kind": srd.choice_count_kind,
        "choice_from": list(srd.choice_from),
    }


def _fill_mastery_choice(existing, srd, edition, report, label):
    """Fill a missing Weapon Mastery choice on unedited SRD rows."""
    if srd.choice_kind != "mastery":
        return

    updates = _choice_fields(srd)
    for row in existing:
        if (
            row.name.lower() != srd.name.lower()
            or not row.is_srd
            or row.edition != edition
            or row.srd_edited
            or row.choice_kind
            or row.choice_count != 0
        ):
            continue

        fields = {
            "name": row.name,
            "level": row.level,
            "restore_with": row.restore_with,
            "resource": row.resource,
            **_numbers(row),
            **updates,
        }
        problems = rules.feature_field_errors(fields)
        if problems:
            reasons = "; ".join(problems.values())
            report.conflicts.append(f"{label} / {srd.name}: {reasons}")
            continue
        for name, value in updates.items():
            setattr(row, name, value)
        row.save(update_fields=list(updates))
        report.filled += 1
        report.lines.append(f"  {label}: filled weapon mastery choice for {srd.name}")


# Choice counts an earlier release seeded as fixed and a later one reads from the level table.
# Each value is (old count, old description).
PREVIOUS_SRD_CHOICE = {
    ("eldritch invocations", "2024"): (
        1,
        "Gain one invocation. You gain more at later levels as the Warlock Features "
        "table shows, and can swap one on each level up. Record later picks as a note.",
    ),
    ("eldritch invocations", "2014"): (
        2,
        "Gain two invocations. You know more at levels 5, 7, 9, 12, 15 and 18 (3 to 8 "
        "in total), and can swap one when you gain a level. Record later picks as a note.",
    ),
}


def _fill_table_choice_count(existing, srd, edition, report, label):
    """Move an old fixed choice count to the level table on unedited SRD rows."""
    previous = PREVIOUS_SRD_CHOICE.get((srd.name.lower(), edition))
    if srd.choice_count_kind != "table" or previous is None:
        return
    old_count, old_description = previous

    for row in existing:
        if (
            row.name.lower() != srd.name.lower()
            or not row.is_srd
            or row.edition != edition
            or row.srd_edited
            or row.choice_kind != "option"
            or row.choice_count_kind != "fixed"
            or row.choice_count != old_count
        ):
            continue

        updates = {"choice_count": 0, "choice_count_kind": "table"}
        fields = {
            "name": row.name,
            "level": row.level,
            "restore_with": row.restore_with,
            "resource": row.resource,
            **_numbers(row),
            "choice_kind": row.choice_kind,
            "choice_from": list(row.choice_from),
            **updates,
        }
        problems = rules.feature_field_errors(fields)
        if problems:
            reasons = "; ".join(problems.values())
            report.conflicts.append(f"{label} / {srd.name}: {reasons}")
            continue
        if row.description == old_description:
            updates["description"] = srd.description
        for name, value in updates.items():
            setattr(row, name, value)
        row.save(update_fields=list(updates))
        report.filled += 1
        report.lines.append(f"  {label}: set table choice count for {srd.name}")


def _fill_tools(existing, srd, edition, report, label):
    """Fill a missing tool grant or tool choice on unedited SRD rows."""
    if not srd.grants_tools and srd.choice_kind != "tool":
        return

    updates = {"grants_tools": list(srd.grants_tools)}
    if srd.choice_kind == "tool":
        updates.update(_choice_fields(srd))
    for row in existing:
        if (
            row.name.lower() != srd.name.lower()
            or not row.is_srd
            or row.edition != edition
            or row.srd_edited
            or row.grants_tools
            or row.choice_kind
            or row.choice_count != 0
            or row.choice_from
        ):
            continue

        fields = {
            "name": row.name,
            "level": row.level,
            "restore_with": row.restore_with,
            "resource": row.resource,
            **_numbers(row),
            **updates,
        }
        problems = rules.feature_field_errors(fields)
        if problems:
            reasons = "; ".join(problems.values())
            report.conflicts.append(f"{label} / {srd.name}: {reasons}")
            continue
        for name, value in updates.items():
            setattr(row, name, value)
        row.save(update_fields=list(updates))
        report.filled += 1
        report.lines.append(f"  {label}: filled tool proficiency for {srd.name}")


def _fill_pool(existing, srd, edition, report, label):
    """Fill pool fields on unedited SRD rows without replacing a club's values."""
    if not srd.resource:
        return
    for row in existing:
        if (
            row.name.lower() != srd.name.lower()
            or not row.is_srd
            or row.edition != edition
            or row.srd_edited
        ):
            continue

        updates = {}
        if (
            srd.uses_kind == "table"
            and not row.uses_kind
            and row.uses_count == 0
            and not row.uses_ability
            and row.level_table == srd.level_table
        ):
            updates["uses_kind"] = "table"
        if not row.resource:
            updates["resource"] = srd.resource
        if not updates:
            continue

        fields = {
            "name": row.name,
            "level": row.level,
            "restore_with": row.restore_with,
            "resource": row.resource,
            **_numbers(row),
            **updates,
        }
        problems = rules.feature_field_errors(fields)
        if problems:
            reasons = "; ".join(problems.values())
            report.conflicts.append(f"{label} / {srd.name}: {reasons}")
            continue
        for name, value in updates.items():
            setattr(row, name, value)
        row.save(update_fields=list(updates))
        report.filled += 1
        report.lines.append(f"  {label}: filled class pool for {srd.name}")


def _fill_recharge(existing, srd, edition, report, label):
    """Upgrade the old recharge on unedited SRD rows."""
    if srd.recharge != "short_one":
        return
    for row in existing:
        if (
            row.name.lower() != srd.name.lower()
            or not row.is_srd
            or row.edition != edition
            or row.srd_edited
            or row.recharge not in PREVIOUS_SRD_RECHARGE
        ):
            continue
        fields = {
            "name": row.name,
            "level": row.level,
            "restore_with": row.restore_with,
            "resource": row.resource,
            **_numbers(row),
            "recharge": srd.recharge,
        }
        problems = rules.feature_field_errors(fields)
        if problems:
            reasons = "; ".join(problems.values())
            report.conflicts.append(f"{label} / {srd.name}: {reasons}")
            continue
        row.recharge = srd.recharge
        row.save(update_fields=["recharge"])
        report.filled += 1
        report.lines.append(f"  {label}: set recharge for {srd.name}")


# Descriptions an earlier release seeded for a row that later gained a restore cost.
PREVIOUS_SRD_DESCRIPTION = {
    ("holy nimbus", "2024"): (
        "As a Bonus Action, fill your aura with sunlight for 10 minutes. Enemies "
        "starting there take Radiant damage. You have Advantage on saves forced by "
        "Fiends and Undead."
    ),
}


def _fill_restore(existing, srd, edition, report, label):
    """Fill a missing restore cost on unedited SRD rows that have uses."""
    if not srd.restore_with:
        return
    old_description = PREVIOUS_SRD_DESCRIPTION.get((srd.name.lower(), edition))
    for row in existing:
        if (
            row.name.lower() != srd.name.lower()
            or not row.is_srd
            or row.edition != edition
            or row.srd_edited
            or not row.uses_kind
            or row.restore_with
        ):
            continue
        fields = {
            "name": row.name,
            "level": row.level,
            "resource": row.resource,
            **_numbers(row),
            "restore_with": dict(srd.restore_with),
        }
        problems = rules.feature_field_errors(fields)
        if problems:
            reasons = "; ".join(problems.values())
            report.conflicts.append(f"{label} / {srd.name}: {reasons}")
            continue
        updates = {"restore_with": dict(srd.restore_with)}
        if old_description is not None and row.description == old_description:
            updates["description"] = srd.description
        for name, value in updates.items():
            setattr(row, name, value)
        row.save(update_fields=list(updates))
        report.filled += 1
        report.lines.append(f"  {label}: set restore cost for {srd.name}")


# Effect lists an earlier release seeded and a later one extended. A row that still holds
# exactly the old list counts as blank, so the new list fills it. A list a club changed stays.
PREVIOUS_SRD_EFFECTS = {
    "draconic resilience": [{"target": "max_hp", "amount": "per_class_level", "value": 1}],
}


def _is_unchanged_previous(row, name):
    old = PREVIOUS_SRD_EFFECTS.get(name.lower())
    return old is not None and row.effects == normalize(list(old))


def _is_without_armor_training(row, srd_effects):
    """True when the row holds the SRD list minus its armor training (the pre-armor seed)."""
    if not any(e.get("target") == "armor_training" for e in srd_effects):
        return False
    older = [e for e in srd_effects if e.get("target") != "armor_training"]
    return bool(older) and row.effects == normalize(older)


def _fill_effects(rows, srd_effects, source_kind, report, label, name, choice_kind=""):
    """Fill the effects of blank SRD rows with the SRD list. Never overwrite a list."""
    if not srd_effects:
        return
    blank = [
        row
        for row in rows
        if (
            not row.effects
            or _is_unchanged_previous(row, name)
            or _is_without_armor_training(row, srd_effects)
        )
        and not getattr(row, "srd_edited", False)
    ]
    if not blank:
        return
    effects = normalize(list(srd_effects))
    problems = effect_errors(effects, source_kind=source_kind, choice_kind=choice_kind)
    if problems:
        report.conflicts.append(f"{label} / {name}: {'; '.join(problems)}")
        return
    for row in blank:
        row.effects = effects
        row.save(update_fields=["effects"])
        report.filled_effects += 1
        report.lines.append(f"  {label}: filled effects for {name}")


def _fill_feature_effects(existing, srd, edition, report, label):
    """Mark matching options and fill missing effects on features and options."""
    rows = [
        f
        for f in existing
        if f.name.lower() == srd.name.lower() and f.is_srd and f.edition == edition
    ]
    if not rows:
        return
    _fill_effects(rows, srd.effects, "feature", report, label, srd.name, srd.choice_kind)
    if not srd.options:
        return
    existing_options = list(FeatureOption.objects.filter(feature__in=rows))
    names = {option.name.lower() for option in srd.options}
    unmarked = [o for o in existing_options if not o.is_srd and o.name.lower() in names]
    if unmarked:
        report.marked_options += FeatureOption.objects.filter(
            pk__in=[o.pk for o in unmarked]
        ).update(is_srd=True)
        for row in unmarked:
            report.lines.append(f"  {label}: marked SRD option {row.name}")
    for row in existing_options:
        if row.srd_edited:
            report.kept_edited.append(f"{label} / {srd.name} / {row.name}")
            report.lines.append(f"  {label}: kept edited option {row.name}")
    for option in srd.options:
        if not option.effects:
            continue
        matches = []
        expected = normalize(list(option.effects))
        for row in existing_options:
            if row.srd_edited or row.name.lower() != option.name.lower():
                continue
            if row.effects == expected:
                continue
            earlier = [e for e in expected if e["target"] != "armor_training"]
            custom = row.effects and row.effects != earlier
            if custom or row.description != option.description:
                report.kept_edited.append(f"{label} / {srd.name} / {row.name}")
                report.lines.append(f"  {label}: kept edited option {row.name}")
                continue
            matches.append(row)
        _fill_effects(matches, option.effects, "option", report, label, option.name)


HELP_FIELDS = {
    "Feat": ("plain_line", "rule_label", "good_first_pick"),
    "Subclass": ("plain_line", "rule_label", "good_first_pick"),
    "FeatureOption": ("plain_line", "rule_label", "good_first_pick"),
    "OptionFeature": ("plain_line", "recommended_pick"),
}


def _help(srd, model_name):
    """Return the help text fields of an SRD item, ready for the model."""
    return {name: getattr(srd, name) for name in HELP_FIELDS[model_name]}


def _fill_help(rows, srd, report, label):
    """Fill blank help text on SRD rows. A club's own text is never replaced."""
    for row in rows:
        if getattr(row, "srd_edited", False):
            continue
        values = _help(srd, type(row).__name__)
        updates = {n: v for n, v in values.items() if v and not getattr(row, n)}
        if not updates:
            continue
        for name, value in updates.items():
            setattr(row, name, value)
        row.save(update_fields=list(updates))
        report.filled_help += 1
        report.lines.append(f"  {label}: filled help text for {row.name}")


def _fill_feature_help(existing, srd, edition, report, label):
    """Fill help text on matching SRD feature rows and on their options."""
    rows = [
        f
        for f in existing
        if f.name.lower() == srd.name.lower() and f.is_srd and f.edition == edition
    ]
    if not rows:
        return
    _fill_help(rows, srd, report, label)
    unedited = [f for f in rows if not f.srd_edited]
    for option in srd.options:
        matches = [
            o
            for o in FeatureOption.objects.filter(feature__in=unedited)
            if o.name.lower() == option.name.lower()
        ]
        _fill_help(matches, option, report, label)


def _collect(attr):
    """Return (item, module edition) pairs for one data name."""
    items = []
    for module in iter_srd_modules():
        edition = module_edition(module)
        items.extend((item, edition) for item in getattr(module, attr, ()))
    return items


def _allowed(edition, editions):
    return edition == BOTH or edition in editions


def _same_edition(queryset, edition):
    """Limit rows to those an item of `edition` would clash with."""
    if edition == BOTH:
        return queryset
    return queryset.filter(edition_q(edition))


def _renamed_copies(rows, srd_names):
    """Return the SRD rows whose name is no SRD name: a club renamed them."""
    return [row for row in rows if row.is_srd and row.name.lower() not in srd_names]


def _keep_renamed(candidates, srd_name, kind, report, label):
    """Report renamed copies of a missing SRD row. Return True when there is any."""
    if not candidates:
        return False
    report.skipped += 1
    for row in candidates:
        entry = f"{kind}: {label} / {row.name}" if label else f"{kind}: {row.name}"
        if entry not in report.kept_edited:
            report.kept_edited.append(entry)
        where = f"{label}: " if label else ""
        report.lines.append(
            f"  {where}kept renamed SRD {kind.lower()} {row.name} (SRD name {srd_name})"
        )
    return True


def _feature_names(sources):
    """Class features and multiclass traits can come from separate modules."""
    names = {}
    for source, module_ed in sources:
        inherited = resolve_edition(source, module_ed)
        for feature in source.features:
            key = (source.name.lower(), resolve_edition(feature, inherited))
            names.setdefault(key, set()).add(feature.name.lower())
    return names


def _seed_features(
    club, source_field, source, srd_source, report, label, inherited, editions, feature_names
):
    """Add missing features and fill supported fields on existing SRD rows."""
    base = OptionFeature.objects.for_club(club).filter(**{source_field: source})
    existing_by_edition = {}
    pending = []

    def flush():
        """Insert the queued features, then their options, in two queries."""
        if not pending:
            return
        OptionFeature.objects.bulk_create([feature for feature, _options in pending])
        options = []
        for feature, feature_options in pending:
            for option in feature_options:
                option.feature = feature
                options.append(option)
        FeatureOption.objects.bulk_create(options)
        pending.clear()

    for i, srd in enumerate(srd_source.features):
        edition = resolve_edition(srd, inherited)
        if not _allowed(edition, editions):
            continue
        if edition not in existing_by_edition:
            existing_by_edition[edition] = list(_same_edition(base, edition))
        existing = existing_by_edition[edition]
        names = {f.name.lower() for f in existing}
        has_subclass_choice = any(f.choice_kind == "subclass" and f.is_active for f in existing)
        key = srd.name.lower()
        fields = {
            "name": srd.name,
            "level": srd.level,
            "description": srd.description,
            "grants_skills": list(srd.grants_skills),
            "grants_saves": list(srd.grants_saves),
            "grants_tools": list(srd.grants_tools),
            **_choice_fields(srd),
            "class_role": srd.class_role,
            "effects": normalize(list(srd.effects)),
            "resource": srd.resource,
            "restore_with": dict(srd.restore_with or {}),
            **_numbers(srd),
        }
        if key in names:
            if pending:
                flush()
            for row in existing:
                if row.name.lower() == key and row.is_srd and row.srd_edited:
                    report.kept_edited.append(f"{label} / {row.name}")
                    report.lines.append(f"  {label}: kept edited feature {row.name}")
            _fill_numbers(existing, srd, edition, fields, report, label)
            _fill_mastery_choice(existing, srd, edition, report, label)
            _fill_tools(existing, srd, edition, report, label)
            _fill_table_choice_count(existing, srd, edition, report, label)
            _fill_pool(existing, srd, edition, report, label)
            _fill_recharge(existing, srd, edition, report, label)
            _fill_restore(existing, srd, edition, report, label)
            _fill_feature_effects(existing, srd, edition, report, label)
            _fill_feature_help(existing, srd, edition, report, label)
            continue
        srd_names = feature_names[srd_source.name.lower(), edition]
        renamed = _renamed_copies([f for f in existing if f.level == srd.level], srd_names)
        if _keep_renamed(renamed, srd.name, "Feature", report, label):
            continue
        problems = rules.feature_field_errors(fields)
        if not problems and srd.choice_kind == "subclass":
            if source_field != "character_class":
                problems = {"choice_kind": "A subclass choice is only on a class feature."}
            elif has_subclass_choice:
                problems = {"choice_kind": "This class already has an active subclass choice."}
        if problems:
            reasons = "; ".join(problems.values())
            report.conflicts.append(f"{label} / {srd.name}: {reasons}")
            continue
        feature = OptionFeature(
            club=club,
            **{source_field: source},
            sort_order=i * 10,
            is_srd=True,
            edition=edition,
            **fields,
            **_help(srd, "OptionFeature"),
        )
        existing.append(feature)
        report.added["features"] += 1
        report.lines.append(f"  {label}: added feature {srd.name}")
        feature_options = []
        for j, option in enumerate(srd.options):
            feature_options.append(
                FeatureOption(
                    is_srd=True,
                    name=option.name,
                    description=option.description,
                    effects=normalize(list(option.effects)),
                    sort_order=j * 10,
                    **_help(option, "FeatureOption"),
                )
            )
            report.added["options"] += 1
        pending.append((feature, feature_options))
    flush()


def _find(model, club, name, **extra):
    return model.objects.for_club(club).filter(name__iexact=name, **extra).first()


def _kept_edited(row, label, report) -> bool:
    """Return True and report the row when a club edited an SRD row: leave it alone."""
    if not (row.is_srd and row.srd_edited):
        return False
    entry = f"{label}: {row.name}"
    if entry not in report.kept_edited:
        report.kept_edited.append(entry)
        report.lines.append(f"  {label}: {row.name}: kept edited {label.lower()}")
    return True


def _fill_hit_dice(club, report):
    """Fill a blank hit die on classes with an SRD name. Both editions share the die."""
    for row in CharacterClass.objects.for_club(club).filter(hit_die__isnull=True):
        die = hit_die_for(row.name)
        if die is None:
            continue
        if _kept_edited(row, "Class", report):
            continue
        row.hit_die = die
        row.save(update_fields=["hit_die"])
        report.filled_hit_dice += 1
        report.lines.append(f"  Class: {row.name}: filled hit die d{die}")


def _fill_speeds(club, report):
    """Fill a blank speed on species with an SRD name, archived ones too."""
    default_edition = club_edition(club)
    for row in Species.objects.for_club(club).filter(speed__isnull=True):
        speed = speed_for(row.name, row.edition or default_edition)
        if speed is None:
            continue
        if _kept_edited(row, "Species", report):
            continue
        row.speed = speed
        row.save(update_fields=["speed"])
        report.filled_speeds += 1
        report.lines.append(f"  Species: {row.name}: filled speed {speed} ft")


def _fill_appearance(club, report):
    """Fill empty usual height and weight ranges on species with an SRD name, archived too."""
    default_edition = club_edition(club)
    rows = Species.objects.for_club(club).filter(
        usual_height_min_in=None,
        usual_height_max_in=None,
        usual_weight_min_lb=None,
        usual_weight_max_lb=None,
    )
    changed = []
    for row in rows:
        values = appearance_for(row.name, row.edition or default_edition)
        if values is None:
            continue
        if _kept_edited(row, "Species", report):
            continue
        (
            row.usual_height_min_in,
            row.usual_height_max_in,
            row.usual_weight_min_lb,
            row.usual_weight_max_lb,
        ) = values
        changed.append(row)
        report.lines.append(f"  Species: {row.name}: filled usual height and weight")
    if changed:
        Species.objects.bulk_update(
            changed,
            [
                "usual_height_min_in",
                "usual_height_max_in",
                "usual_weight_min_lb",
                "usual_weight_max_lb",
            ],
        )
        report.filled_appearance += len(changed)


def _fill_sizes(club, report):
    """Fill empty sizes on species with an SRD name, archived ones too."""
    default_edition = club_edition(club)
    for row in Species.objects.for_club(club).filter(sizes=[]):
        sizes = sizes_for(row.name, row.edition or default_edition)
        if sizes is None:
            continue
        if _kept_edited(row, "Species", report):
            continue
        row.sizes = sizes
        row.save(update_fields=["sizes"])
        report.filled_sizes += 1
        report.lines.append(f"  Species: {row.name}: filled sizes {', '.join(sizes)}")


def seed_srd_features(club, apply=True, editions=None) -> SeedReport:
    """Add missing SRD features, subclasses and feats to a club.

    Args:
        club: The club to seed.
        apply: When false, run everything and roll it back, so the report
            shows what an apply would do.

    Returns:
        SeedReport: counts and lines for the run.
    """
    report = SeedReport()
    editions = SEEDED_EDITIONS if editions is None else tuple(editions)
    with transaction.atomic():
        for kind, model, attr, source_field in (
            ("Class", CharacterClass, "CLASSES", "character_class"),
            ("Species", Species, "SPECIES", "species"),
            ("Background", Background, "BACKGROUNDS", "background"),
        ):
            sources = _collect(attr)
            feature_names = _feature_names(sources)
            for srd, module_ed in sources:
                inherited = resolve_edition(srd, module_ed)
                label = f"{kind}: {srd.name}"
                option = _find(model, club, srd.name)
                if option is None and kind == "Species" and srd.name in CATCH_UP_SPECIES:
                    option = Species.objects.create(
                        club=club,
                        name=srd.name,
                        edition=inherited,
                        summary=SPECIES_SUMMARIES.get(srd.name, ""),
                        is_srd=srd.name in SRD_SPECIES,
                        sort_order=DEFAULT_SPECIES.index(srd.name) * 10,
                    )
                    report.created_species.append(srd.name)
                    report.lines.append(f"  Species: created species {srd.name}")
                if option is None:
                    report.no_match.append(label)
                    continue
                _seed_features(
                    club,
                    source_field,
                    option,
                    srd,
                    report,
                    label,
                    inherited,
                    editions,
                    feature_names,
                )
                if source_field == "character_class":
                    _seed_subclasses(club, option, srd.subclasses, report, inherited, editions)
        _seed_feats(club, report, editions)
        _fill_hit_dice(club, report)
        _fill_speeds(club, report)
        _fill_sizes(club, report)
        _fill_appearance(club, report)
        report.marked_first = class_roles.mark_first_class_traits(club)
        if report.marked_first:
            report.lines.append(f"  Marked {report.marked_first} Core Traits as first class only")
        if not apply:
            transaction.set_rollback(True)
    return report


def _matches_edition(row, edition):
    return edition == BOTH or row.edition in (edition, BOTH)


def _renamed_subclasses(rows, srd, edition, names_by_edition):
    """Return the SRD subclasses of a class that stand for a missing SRD subclass.

    A row of the same edition counts when its name is no SRD name. A row of
    another edition counts when it has the SRD name there, but no SRD subclass
    of that edition has it: a club moved the row to the other edition.
    """
    found = []
    for row in rows:
        if not row.is_srd:
            continue
        name = row.name.lower()
        if row.edition in (edition, BOTH):
            if name not in names_by_edition.get(edition, ()):
                found.append(row)
        elif name == srd.name.lower() and name not in names_by_edition.get(row.edition, ()):
            found.append(row)
    return found


def _seed_subclasses(club, character_class, srd_subclasses, report, inherited, editions):
    names_by_edition = {}
    for srd_class, class_edition in _collect("CLASSES"):
        if srd_class.name.lower() != character_class.name.lower():
            continue
        for srd in srd_class.subclasses:
            edition = resolve_edition(srd, resolve_edition(srd_class, class_edition))
            names_by_edition.setdefault(edition, set()).add(srd.name.lower())
    feature_names = _feature_names((srd, inherited) for srd in srd_subclasses)
    subclasses = list(Subclass.objects.for_club(club).filter(character_class=character_class))
    for i, srd in enumerate(srd_subclasses):
        edition = resolve_edition(srd, inherited)
        if not _allowed(edition, editions):
            continue
        subclass = next(
            (
                row
                for row in subclasses
                if row.name.lower() == srd.name.lower() and _matches_edition(row, edition)
            ),
            None,
        )
        if subclass is None:
            renamed = _renamed_subclasses(subclasses, srd, edition, names_by_edition)
            if _keep_renamed(
                renamed, srd.name, "Subclass", report, f"Class: {character_class.name}"
            ):
                if len(renamed) == 1:
                    _seed_features(
                        club,
                        "subclass",
                        renamed[0],
                        srd,
                        report,
                        f"Subclass: {character_class.name} / {renamed[0].name}",
                        edition,
                        editions,
                        feature_names,
                    )
                continue
            subclass = Subclass.objects.create(
                club=club,
                character_class=character_class,
                name=srd.name,
                description=srd.description,
                sort_order=i * 10,
                is_srd=True,
                edition=edition,
                **_help(srd, "Subclass"),
            )
            subclasses.append(subclass)
            report.added["subclasses"] += 1
            report.lines.append(f"  Class: {character_class.name}: added subclass {srd.name}")
        else:
            report.skipped += 1
            if subclass.is_srd and subclass.edition == edition:
                _fill_help([subclass], srd, report, f"Class: {character_class.name}")
            if subclass.is_srd and subclass.srd_edited:
                report.kept_edited.append(f"Subclass: {character_class.name} / {subclass.name}")
                report.lines.append(
                    f"  Class: {character_class.name}: kept edited subclass {subclass.name}"
                )
        _seed_features(
            club,
            "subclass",
            subclass,
            srd,
            report,
            f"Subclass: {character_class.name} / {srd.name}",
            edition,
            editions,
            feature_names,
        )


def _seed_feats(club, report, editions):
    feats = _collect("FEATS")
    names_by_edition = {}
    for srd, module_ed in feats:
        names_by_edition.setdefault(resolve_edition(srd, module_ed), set()).add(srd.name.lower())
    club_feats = list(Feat.objects.for_club(club))
    for i, (srd, module_ed) in enumerate(feats):
        edition = resolve_edition(srd, module_ed)
        if not _allowed(edition, editions):
            continue
        matching_edition = [row for row in club_feats if _matches_edition(row, edition)]
        existing = [row for row in matching_edition if row.name.lower() == srd.name.lower()]
        if existing:
            report.skipped += 1
            rows = [f for f in existing if f.is_srd and f.edition == edition]
            for row in rows:
                if row.srd_edited:
                    report.kept_edited.append(f"Feat: {row.name}")
                    report.lines.append(f"  Feat: kept edited feat {row.name}")
            _fill_effects(rows, srd.effects, "feat", report, "Feat", srd.name)
            _fill_help(rows, srd, report, "Feat")
            continue
        same_category = [row for row in matching_edition if row.category == srd.category]
        renamed = _renamed_copies(same_category, names_by_edition[edition])
        if _keep_renamed(renamed, srd.name, "Feat", report, ""):
            continue
        feat = Feat.objects.create(
            club=club,
            name=srd.name,
            category=srd.category,
            prerequisite=srd.prerequisite,
            repeatable=srd.repeatable,
            description=srd.description,
            sort_order=i * 10,
            effects=normalize(list(srd.effects)),
            is_srd=True,
            edition=edition,
            **_help(srd, "Feat"),
        )
        club_feats.append(feat)
        report.added["feats"] += 1
        report.lines.append(f"  Feat: added {srd.name}")
