"""Map terrains: one fixed catalogue. Single source of truth for keys, labels and colours."""

from typing import NamedTuple

from django.db import models


class Terrain(models.TextChoices):
    FOREST = "forest", "Forest"
    PLAINS = "plains", "Plains"
    HILLS = "hills", "Hills"
    MOUNTAINS = "mountains", "Mountains"
    WATER = "water", "Water"
    SWAMP = "swamp", "Swamp"
    DESERT = "desert", "Desert"


class TerrainStyle(NamedTuple):
    key: str
    label: str
    base: str
    ink: str


_COLOURS = {
    Terrain.FOREST: ("#cfe5c0", "#3f7a3a"),
    Terrain.PLAINS: ("#eef3c9", "#8a9a3c"),
    Terrain.HILLS: ("#e6dcb8", "#8c7440"),
    Terrain.MOUNTAINS: ("#d9d4cc", "#5f5850"),
    Terrain.WATER: ("#c6e0f2", "#3a78a8"),
    Terrain.SWAMP: ("#cfdcc8", "#4f6b4a"),
    Terrain.DESERT: ("#f3e3b5", "#b0884a"),
}

TERRAINS = tuple(TerrainStyle(t.value, t.label, *_COLOURS[t]) for t in Terrain)
TERRAIN_BY_KEY = {style.key: style for style in TERRAINS}


def terrain_label(key):
    style = TERRAIN_BY_KEY.get(key)
    return style.label if style else ""
