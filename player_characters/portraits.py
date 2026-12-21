"""The portrait registry for character silhouettes and colours.

Art contract for the SVG files (`static/img/portraits/<key>.svg`):

    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 160">
      <path id="art" fill="currentColor" fill-rule="evenodd" d="..."/>
    </svg>

One path with `id="art"`. No strokes and no text. Head and shoulders fill the
frame, with the shoulders on the bottom edge. Keep `xmlns` (see U555).
`components/portrait.html` draws the file with `<use href="...#art">`, so the art
takes the text colour of the disc.
"""

import re
from dataclasses import dataclass

DEFAULT_COLOR = "crimson"
PORTRAIT_DIR = "img/portraits"


@dataclass(frozen=True)
class Silhouette:
    key: str
    label: str
    species: str
    number: int

    @property
    def static_path(self):
        return f"{PORTRAIT_DIR}/{self.key}.svg"


@dataclass(frozen=True)
class PortraitColor:
    key: str
    label: str
    hex: str
    token: str


SPECIES_SETS = (
    ("aarakocra", "Aarakocra"),
    ("aasimar", "Aasimar"),
    ("changeling", "Changeling"),
    ("dragonborn", "Dragonborn"),
    ("dwarf", "Dwarf"),
    ("elf", "Elf"),
    ("firbolg", "Firbolg"),
    ("genasi", "Genasi"),
    ("gnome", "Gnome"),
    ("goliath", "Goliath"),
    ("half_elf", "Half-Elf"),
    ("half_orc", "Half-Orc"),
    ("halfling", "Halfling"),
    ("human", "Human"),
    ("kalashtar", "Kalashtar"),
    ("kenku", "Kenku"),
    ("khoravar", "Khoravar"),
    ("orc", "Orc"),
    ("shifter", "Shifter"),
    ("tabaxi", "Tabaxi"),
    ("tiefling", "Tiefling"),
    ("tortle", "Tortle"),
    ("warforged", "Warforged"),
)

_SPECIES_BY_SET = dict(SPECIES_SETS)
_EDITION_TOKEN = re.compile(r"\b(?:srd|\d+(?:\.\d+)*)\b")


def _name_key(name):
    """Fold a species name: no case, no edition label, no spaces or punctuation."""
    text = _EDITION_TOKEN.sub(" ", (name or "").casefold())
    return re.sub(r"[\W_]+", "", text)


_SET_BY_NAME = {_name_key(label): key for key, label in SPECIES_SETS}


def _sil(set_key, number):
    species = _SPECIES_BY_SET[set_key]
    return Silhouette(f"{set_key}_{number}", f"{species} {number}", species, number)


SILHOUETTES = (
    _sil("orc", 1),
    _sil("halfling", 1),
    _sil("human", 1),
    _sil("elf", 1),
    _sil("dwarf", 1),
    _sil("human", 2),
    _sil("dragonborn", 1),
    _sil("dragonborn", 2),
    _sil("dragonborn", 3),
    _sil("dragonborn", 4),
    _sil("dragonborn", 5),
    _sil("elf", 2),
    _sil("elf", 3),
    _sil("elf", 4),
    _sil("elf", 5),
    _sil("halfling", 2),
    _sil("halfling", 3),
    _sil("halfling", 4),
    _sil("halfling", 5),
    _sil("tiefling", 1),
    _sil("tiefling", 2),
    _sil("gnome", 1),
    _sil("goliath", 1),
    _sil("goliath", 2),
    _sil("goliath", 3),
    _sil("goliath", 4),
    _sil("goliath", 5),
    _sil("gnome", 2),
    _sil("gnome", 3),
    _sil("gnome", 4),
    _sil("gnome", 5),
    _sil("dwarf", 2),
    _sil("dwarf", 3),
    _sil("dwarf", 4),
    _sil("dwarf", 5),
    _sil("human", 3),
    _sil("half_elf", 1),
    _sil("half_elf", 2),
    _sil("half_elf", 3),
    _sil("half_elf", 4),
    _sil("half_elf", 5),
    _sil("half_orc", 1),
    _sil("half_orc", 2),
    _sil("half_orc", 3),
    _sil("half_orc", 4),
    _sil("half_orc", 5),
    _sil("human", 4),
    _sil("human", 5),
    _sil("orc", 2),
    _sil("orc", 3),
    _sil("orc", 4),
    _sil("orc", 5),
    _sil("tiefling", 3),
    _sil("tiefling", 4),
    _sil("tiefling", 5),
    _sil("aasimar", 1),
    _sil("aasimar", 2),
    _sil("aasimar", 3),
    _sil("aasimar", 4),
    _sil("aasimar", 5),
    _sil("changeling", 1),
    _sil("changeling", 2),
    _sil("changeling", 3),
    _sil("changeling", 4),
    _sil("changeling", 5),
    _sil("kalashtar", 1),
    _sil("kalashtar", 2),
    _sil("kalashtar", 3),
    _sil("kalashtar", 4),
    _sil("kalashtar", 5),
    _sil("khoravar", 1),
    _sil("khoravar", 2),
    _sil("khoravar", 3),
    _sil("khoravar", 4),
    _sil("khoravar", 5),
    _sil("firbolg", 1),
    _sil("firbolg", 2),
    _sil("firbolg", 3),
    _sil("firbolg", 4),
    _sil("firbolg", 5),
    _sil("genasi", 1),
    _sil("genasi", 2),
    _sil("genasi", 3),
    _sil("genasi", 4),
    _sil("genasi", 5),
    _sil("shifter", 1),
    _sil("shifter", 2),
    _sil("shifter", 3),
    _sil("shifter", 4),
    _sil("shifter", 5),
    _sil("warforged", 1),
    _sil("warforged", 2),
    _sil("warforged", 3),
    _sil("warforged", 4),
    _sil("warforged", 5),
    _sil("aarakocra", 1),
    _sil("aarakocra", 2),
    _sil("aarakocra", 3),
    _sil("aarakocra", 4),
    _sil("aarakocra", 5),
    _sil("kenku", 1),
    _sil("kenku", 2),
    _sil("kenku", 3),
    _sil("kenku", 4),
    _sil("kenku", 5),
    _sil("tabaxi", 1),
    _sil("tabaxi", 2),
    _sil("tabaxi", 3),
    _sil("tabaxi", 4),
    _sil("tabaxi", 5),
    _sil("tortle", 1),
    _sil("tortle", 2),
    _sil("tortle", 3),
    _sil("tortle", 4),
    _sil("tortle", 5),
)

ALIASES = {
    "orc_barbarian": "orc_1",
    "halfling_bard": "halfling_1",
    "human_cleric": "human_1",
    "elf_druid": "elf_1",
    "dwarf_fighter": "dwarf_1",
    "human_monk": "human_2",
    "dragonborn_paladin": "dragonborn_1",
    "elf_ranger": "elf_2",
    "halfling_rogue": "halfling_2",
    "tiefling_sorcerer": "tiefling_1",
    "tiefling_warlock": "tiefling_2",
    "gnome_wizard": "gnome_1",
    "goliath_fighter": "goliath_1",
    "gnome_rogue": "gnome_2",
    "dwarf_cleric": "dwarf_2",
    "human_wizard": "human_3",
}

COLORS = (
    PortraitColor("crimson", "Crimson", "#b8322e", "--wm-accent"),
    PortraitColor("ember", "Ember", "#a23d12", "--wm-shop-ember-deep"),
    PortraitColor("parchment", "Parchment", "#6f5320", "--wm-shop-parchment-deep"),
    PortraitColor("forest", "Forest", "#2f6b3a", "--wm-shop-forest-deep"),
    PortraitColor("ocean", "Ocean", "#1f5f93", "--wm-shop-ocean-deep"),
    PortraitColor("teal", "Teal", "#0b6b66", "--wm-stall-deep"),
    PortraitColor("violet", "Violet", "#6a3f9a", "--wm-shop-violet-deep"),
    PortraitColor("slate", "Slate", "#46505c", "--wm-shop-slate-deep"),
)

_SILHOUETTE_BY_KEY = {s.key: s for s in SILHOUETTES}
COLOR_CHOICES = [(c.key, c.label) for c in COLORS]


def canonical(key):
    """Return the current key for a known silhouette, or an empty string."""
    key = ALIASES.get(key, key)
    return key if key in _SILHOUETTE_BY_KEY else ""


def silhouette(key):
    """Return the silhouette for a current or legacy key, or None."""
    return _SILHOUETTE_BY_KEY.get(canonical(key))


def set_key_for_name(name):
    """Return the portrait set for a species name, or None."""
    folded = _name_key(name)
    return _SET_BY_NAME.get(folded) if folded else None


def in_set(set_key):
    """Return the silhouettes in a set in number order."""
    species = _SPECIES_BY_SET.get(set_key)
    return sorted((s for s in SILHOUETTES if s.species == species), key=lambda s: s.number)


def ordered_for(species_names):
    """Put matching species first and keep registry order within each group."""
    if isinstance(species_names, str):
        species_names = [species_names]
    names = {name.strip().casefold() for name in species_names or () if name}
    return sorted(SILHOUETTES, key=lambda s: s.species.casefold() not in names)
