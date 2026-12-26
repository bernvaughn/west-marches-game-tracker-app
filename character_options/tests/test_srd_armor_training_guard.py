"""An SRD class row whose text names armor training must carry an armor_training effect."""

import re

import pytest

from character_options.srd import iter_srd_modules

pytestmark = pytest.mark.story("U1661")

NAMES_TRAINING = re.compile(r"light armor|medium armor|heavy armor|all armor|shields", re.I)

# Rows that name armor or shields but give no training. Each has its reason.
NOT_TRAINING = {
    "Rage": "rules for raging in armor",
    "Fast Movement": "speed bonus that heavy armor cancels",
    "Persistent Rage": "rage ends when you put on armor",
    "Roving": "speed bonus that heavy armor cancels",
}


def _rows():
    """Yield (edition, label, name, description, effects) for every class-side row."""
    for module in iter_srd_modules():
        for cls in getattr(module, "CLASSES", ()):
            edition = cls.edition or getattr(module, "EDITION", "2024")
            features = list(cls.features)
            for sub in cls.subclasses:
                yield edition, f"{cls.name}/{sub.name}", sub.name, sub.description, ()
                features += sub.features
            for feature in features:
                label = f"{cls.name}/{feature.name}"
                yield edition, label, feature.name, feature.description, feature.effects
                for option in feature.options:
                    yield (
                        edition,
                        f"{label}/{option.name}",
                        option.name,
                        option.description,
                        option.effects,
                    )


def _unguarded():
    return [
        f"{edition} {label}"
        for edition, label, name, text, effects in _rows()
        if NAMES_TRAINING.search(text)
        and name not in NOT_TRAINING
        and not any(e["target"] == "armor_training" for e in effects)
    ]


def test_every_row_that_names_armor_training_holds_it():
    assert _unguarded() == []


def test_the_guard_sees_both_editions():
    editions = {edition for edition, *_ in _rows()}
    assert {"2014", "2024"} <= editions
