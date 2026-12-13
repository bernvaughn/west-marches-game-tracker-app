"""Shared building catalog for every kind of place on the street (Round 46).

`Building` is the one choice list for shops, quests, downtime actions and the
fixed town fixtures. `Shop.Building` stays as an alias so existing imports and
tests keep working. The player stall art (`player_stall.svg`) stays outside the
choices: it is the stall's own look, not a pickable building.

`FILLER_SHAPES` keeps the original ten keys in their original order. Blank
lots (position gaps) pick their filler art from this list, so adding new keys
never changes the filler art of an existing club (U253).
"""

from django.db import models


class Building(models.TextChoices):
    INN = "inn", "Timber inn"
    SMITHY = "smithy", "Smithy"
    TOWER = "tower", "Mage's tower"
    STALL = "stall", "Market stall"
    TENT = "tent", "Tent"
    APOTHECARY = "apothecary", "Apothecary"
    GENERAL_STORE = "general_store", "General store"
    GUILD_HALL = "guild_hall", "Guild hall"
    CHAPEL = "chapel", "Chapel"
    STABLE = "stable", "Stable"
    ROAD_OUT = "road_out", "Road out of town"
    CROSSROADS = "crossroads", "Crossroads"
    CARAVAN = "caravan", "Caravan leaving"
    PACK_TRAIN = "pack_train", "Pack train"
    SHEPHERD = "shepherd", "Shepherd and flock"
    DROVER = "drover", "Drover and cattle"
    BUILDING_SITE = "building_site", "Building site"
    COTTAGE_RAISING = "cottage_raising", "Cottage raising"


# The original ten building keys, in their original order. Blank-lot filler
# art comes from this list so existing clubs keep their filler unchanged.
FILLER_SHAPES = [
    Building.INN,
    Building.SMITHY,
    Building.TOWER,
    Building.STALL,
    Building.TENT,
    Building.APOTHECARY,
    Building.GENERAL_STORE,
    Building.GUILD_HALL,
    Building.CHAPEL,
    Building.STABLE,
]
