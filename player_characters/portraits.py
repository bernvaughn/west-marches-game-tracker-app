"""The portrait registry: 16 silhouettes and 8 colours for a character.

Art contract for the SVG files (`static/img/portraits/<key>.svg`):

    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 160">
      <path id="art" fill="currentColor" fill-rule="evenodd" d="..."/>
    </svg>

One path with `id="art"`. No strokes and no text. Head and shoulders fill the
frame, with the shoulders on the bottom edge. Keep `xmlns` (see U555).
`components/portrait.html` draws the file with `<use href="...#art">`, so the art
takes the text colour of the disc.
"""

from dataclasses import dataclass

DEFAULT_COLOR = "crimson"
PORTRAIT_DIR = "img/portraits"


@dataclass(frozen=True)
class Silhouette:
    key: str
    label: str
    species: str
    char_class: str

    @property
    def static_path(self):
        return f"{PORTRAIT_DIR}/{self.key}.svg"


@dataclass(frozen=True)
class PortraitColor:
    key: str
    label: str
    hex: str
    token: str


def _sil(species, char_class):
    key = f"{species}_{char_class}".lower()
    return Silhouette(key, f"{species} {char_class.lower()}", species, char_class)


SILHOUETTES = (
    _sil("Orc", "Barbarian"),
    _sil("Halfling", "Bard"),
    _sil("Human", "Cleric"),
    _sil("Elf", "Druid"),
    _sil("Dwarf", "Fighter"),
    _sil("Human", "Monk"),
    _sil("Dragonborn", "Paladin"),
    _sil("Elf", "Ranger"),
    _sil("Halfling", "Rogue"),
    _sil("Tiefling", "Sorcerer"),
    _sil("Tiefling", "Warlock"),
    _sil("Gnome", "Wizard"),
    _sil("Goliath", "Fighter"),
    _sil("Gnome", "Rogue"),
    _sil("Dwarf", "Cleric"),
    _sil("Human", "Wizard"),
)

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

SILHOUETTE_CHOICES = [(s.key, s.label) for s in SILHOUETTES]
COLOR_CHOICES = [(c.key, c.label) for c in COLORS]


def silhouette(key):
    """Return the silhouette with this key, or None."""
    for entry in SILHOUETTES:
        if entry.key == key:
            return entry
    return None


def ordered_for(species_names, char_class_names):
    """All silhouettes, those matching a species or class first (registry order kept)."""
    species = _fold(species_names)
    classes = _fold(char_class_names)
    matches = [
        s for s in SILHOUETTES if s.species.lower() in species or s.char_class.lower() in classes
    ]
    rest = [s for s in SILHOUETTES if s not in matches]
    return matches + rest


def _fold(names):
    if not names:
        return set()
    if isinstance(names, str):
        names = [names]
    return {n.strip().lower() for n in names if n}
