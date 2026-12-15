"""SRD data shape. Each data module adds any of CLASSES, SPECIES, BACKGROUNDS, FEATS."""

import importlib
import pkgutil
from dataclasses import dataclass

DATA_NAMES = ("CLASSES", "SPECIES", "BACKGROUNDS", "FEATS")


@dataclass(frozen=True)
class SrdOption:
    name: str
    description: str = ""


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


@dataclass(frozen=True)
class SrdSubclass:
    name: str
    description: str
    features: tuple = ()


@dataclass(frozen=True)
class SrdClass:
    name: str
    features: tuple = ()
    subclasses: tuple = ()


@dataclass(frozen=True)
class SrdSpecies:
    name: str
    features: tuple = ()


@dataclass(frozen=True)
class SrdBackground:
    name: str
    features: tuple = ()


@dataclass(frozen=True)
class SrdFeat:
    name: str
    category: str
    description: str
    prerequisite: str = ""
    repeatable: bool = False


def iter_srd_modules():
    """Yield every data module in this package, sorted by name."""
    names = sorted(m.name for m in pkgutil.iter_modules(__path__) if not m.name.startswith("_"))
    for name in names:
        yield importlib.import_module(f"{__name__}.{name}")
