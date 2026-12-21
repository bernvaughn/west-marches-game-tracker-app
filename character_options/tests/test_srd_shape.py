"""Shape checks for SRD data modules in character_options/srd/."""

import types

import pytest

from character_options import rules
from character_options.effects import effect_errors, normalize
from character_options.srd import (
    DATA_NAMES,
    SrdBackground,
    SrdClass,
    SrdFeat,
    SrdFeature,
    SrdSpecies,
    SrdSubclass,
    iter_srd_modules,
)

EXPECTED = {
    "CLASSES": SrdClass,
    "SPECIES": SrdSpecies,
    "BACKGROUNDS": SrdBackground,
    "FEATS": SrdFeat,
}


def _dupes(names):
    seen, dupes = set(), set()
    for name in names:
        low = name.strip().lower()
        (dupes if low in seen else seen).add(low)
    return dupes


def _effect_errors(where, effects, source_kind, choice_kind=""):
    found = effect_errors(
        normalize(list(effects)), source_kind=source_kind, choice_kind=choice_kind
    )
    return [f"{where}: {m}" for m in found]


def _feature_errors(label, features, allow_subclass_choice):
    errors = []
    for dupe in _dupes(f.name for f in features):
        errors.append(f"{label}: duplicate feature name {dupe!r}")
    for feature in features:
        where = f"{label}/{feature.name}"
        if not isinstance(feature, SrdFeature):
            errors.append(f"{where}: not an SrdFeature")
            continue
        fields = {
            "name": feature.name,
            "level": feature.level,
            "description": feature.description,
            "grants_skills": list(feature.grants_skills),
            "grants_saves": list(feature.grants_saves),
            "choice_kind": feature.choice_kind,
            "choice_count": feature.choice_count,
            "choice_count_kind": feature.choice_count_kind,
            "choice_from": list(feature.choice_from),
            "class_role": feature.class_role,
            "uses_kind": feature.uses_kind,
            "uses_count": feature.uses_count,
            "uses_ability": feature.uses_ability,
            "recharge": feature.recharge,
            "level_table": feature.level_table or {},
        }
        errors += [f"{where}: {m}" for m in rules.feature_field_errors(fields).values()]
        if len(feature.description) > rules.SRD_SUMMARY_MAX:
            errors.append(f"{where}: description over {rules.SRD_SUMMARY_MAX}")
        if feature.choice_kind == "subclass" and not allow_subclass_choice:
            errors.append(f"{where}: subclass choice only on a class")
        if feature.class_role != "any" and not allow_subclass_choice:
            errors.append(f"{where}: class role only on a class")
        errors += _effect_errors(where, feature.effects, "feature", feature.choice_kind)
        for dupe in _dupes(o.name for o in feature.options):
            errors.append(f"{where}: duplicate option {dupe!r}")
        for option in feature.options:
            if not option.name.strip() or len(option.name) > rules.OPTION_NAME_MAX:
                errors.append(f"{where}: bad option name {option.name!r}")
            if len(option.description) > rules.OPTION_DESCRIPTION_MAX:
                errors.append(f"{where}: option {option.name!r} description too long")
            errors += _effect_errors(f"{where}/{option.name}", option.effects, "option")
    return errors


def srd_module_errors(module):
    """Return a list of shape errors for one SRD data module."""
    errors = []
    for attr in DATA_NAMES:
        entries = getattr(module, attr, ())
        if not isinstance(entries, (tuple, list)):
            errors.append(f"{attr}: must be a tuple or list")
            continue
        for dupe in _dupes(getattr(e, "name", "") for e in entries):
            errors.append(f"{attr}: duplicate name {dupe!r}")
        for entry in entries:
            label = f"{attr}/{getattr(entry, 'name', '?')}"
            if not isinstance(entry, EXPECTED[attr]):
                errors.append(f"{label}: not a {EXPECTED[attr].__name__}")
                continue
            if not entry.name.strip() or len(entry.name) > 60:
                errors.append(f"{label}: bad name length")
            if isinstance(entry, SrdFeat):
                if entry.category not in rules.FEAT_CATEGORY_KEYS:
                    errors.append(f"{label}: bad category {entry.category!r}")
                if len(entry.description) > rules.SRD_SUMMARY_MAX:
                    errors.append(f"{label}: description over {rules.SRD_SUMMARY_MAX}")
                if len(entry.prerequisite) > rules.PREREQUISITE_MAX:
                    errors.append(f"{label}: prerequisite too long")
                errors += _effect_errors(label, entry.effects, "feat")
                continue
            is_class = isinstance(entry, SrdClass)
            errors += _feature_errors(label, entry.features, is_class)
            for sub in getattr(entry, "subclasses", ()):
                sub_label = f"{label}/{sub.name}"
                if not isinstance(sub, SrdSubclass):
                    errors.append(f"{sub_label}: not an SrdSubclass")
                    continue
                if not sub.name.strip() or len(sub.name) > 60:
                    errors.append(f"{sub_label}: bad name length")
                if len(sub.description) > rules.SRD_SUMMARY_MAX:
                    errors.append(f"{sub_label}: description over {rules.SRD_SUMMARY_MAX}")
                errors += _feature_errors(sub_label, sub.features, False)
            for dupe in _dupes(s.name for s in getattr(entry, "subclasses", ())):
                errors.append(f"{label}: duplicate subclass {dupe!r}")
    return errors


@pytest.mark.story("U333")
def test_every_srd_module_has_the_right_shape():
    for module in iter_srd_modules():
        assert srd_module_errors(module) == [], module.__name__


@pytest.mark.story("U333")
def test_checker_reports_a_bad_module():
    bad = types.SimpleNamespace(
        CLASSES=(
            SrdClass(
                "Fighter",
                features=(
                    SrdFeature("Skills", 0, "x", grants_skills=("nope",)),
                    SrdFeature("Skills", 1, "x" * 500),
                    SrdFeature("Odd", 1, "x", class_role="sideways"),
                    SrdFeature("Rage", 1, "x", uses_kind="fixed", uses_count=0),
                    SrdFeature("Dice", 1, "x", level_table={"columns": [], "rows": []}),
                ),
            ),
        ),
        SPECIES=(
            SrdSpecies(
                "Elf",
                features=(
                    SrdFeature("Pick", 1, "x", "", (), "subclass", 1),
                    SrdFeature("Lead", 1, "x", class_role="first"),
                ),
            ),
        ),
        FEATS=(SrdFeat("Alert", "bogus", "x"),),
    )
    errors = srd_module_errors(bad)
    text = "\n".join(errors)
    for expected in (
        "duplicate feature",
        "nope",
        "over 400",
        "subclass choice only",
        "category",
        "Unknown class role",
        "class role only",
    ):
        assert expected in text


@pytest.mark.story("U633")
def test_checker_reports_a_bad_effect():
    bad = types.SimpleNamespace(
        FEATS=(SrdFeat("Alert", "origin", "x", effects=({"target": "nope"},)),),
    )
    assert "Unknown target" in "\n".join(srd_module_errors(bad))


@pytest.mark.story("U333")
def test_iter_srd_modules_skips_underscore_names():
    assert all(not m.__name__.rsplit(".", 1)[-1].startswith("_") for m in iter_srd_modules())
