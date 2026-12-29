"""SRD data shape. Each data module adds any of CLASSES, SPECIES, BACKGROUNDS, FEATS.

A module may set `EDITION` ("2014" or "2024"; default "2024"). An item's own `edition`
overrides its parent's, which overrides the module's. "" means both editions.
"""

import importlib
import pkgutil
from dataclasses import dataclass

DATA_NAMES = ("CLASSES", "SPECIES", "BACKGROUNDS", "FEATS")


@dataclass(frozen=True)
class SrdOption:
    name: str
    description: str = ""
    effects: tuple = ()
    plain_line: str = ""
    rule_label: str = ""
    good_first_pick: bool = False


@dataclass(frozen=True)
class SrdFeature:
    name: str
    level: int
    description: str
    grants_skills: tuple = ()
    grants_saves: tuple = ()
    choice_kind: str = ""
    choice_count: int = 0
    choice_from: tuple = ()
    class_role: str = "any"
    options: tuple = ()
    edition: str | None = None
    uses_kind: str = ""
    uses_count: int = 0
    uses_ability: str = ""
    recharge: str = ""
    level_table: dict | None = None
    effects: tuple = ()
    resource: str = ""
    choice_count_kind: str = "fixed"
    plain_line: str = ""
    recommended_pick: str = ""
    grants_tools: tuple = ()
    restore_with: dict | None = None


@dataclass(frozen=True)
class SrdSubclass:
    name: str
    description: str
    features: tuple = ()
    edition: str | None = None
    plain_line: str = ""
    rule_label: str = ""
    good_first_pick: bool = False


@dataclass(frozen=True)
class SrdClass:
    name: str
    features: tuple = ()
    subclasses: tuple = ()
    edition: str | None = None


@dataclass(frozen=True)
class SrdSpecies:
    name: str
    features: tuple = ()
    edition: str | None = None


@dataclass(frozen=True)
class SrdBackground:
    name: str
    features: tuple = ()
    edition: str | None = None


@dataclass(frozen=True)
class SrdFeat:
    name: str
    category: str
    description: str
    prerequisite: str = ""
    repeatable: bool = False
    edition: str | None = None
    effects: tuple = ()
    plain_line: str = ""
    rule_label: str = ""
    good_first_pick: bool = False


def raise_score(ability, value, cap=None):
    """Return an effect that adds `value` to one ability score."""
    return {"target": "ability", "key": ability, "amount": "fixed", "value": value, "cap": cap}


def raise_choice(count, *, value=1, choose_from=(), same_max=1, cap=None):
    """Return an effect that lets the player add `value` to `count` ability scores."""
    return {
        "target": "ability",
        "key": "choice",
        "choose": {"count": count, "from": list(choose_from), "same_max": same_max},
        "amount": "fixed",
        "value": value,
        "cap": cap,
    }


def max_hp_per_level(value=1):
    """Return an effect that adds `value` max HP per character level."""
    return {"target": "max_hp", "amount": "per_level", "value": value}


def max_hp_per_class_level(value=1):
    """Return an effect that adds `value` max HP per level in the class."""
    return {"target": "max_hp", "amount": "per_class_level", "value": value}


def module_edition(module):
    """Return the edition a data module sets, default 2024."""
    return getattr(module, "EDITION", "2024")


def resolve_edition(item, inherited):
    """Return the item's own edition, else the one it inherits."""
    return item.edition if item.edition is not None else inherited


def iter_srd_modules():
    """Yield every data module in this package, sorted by name."""
    names = sorted(m.name for m in pkgutil.iter_modules(__path__) if not m.name.startswith("_"))
    for name in names:
        yield importlib.import_module(f"{__name__}.{name}")
