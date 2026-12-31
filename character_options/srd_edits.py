"""Mark an SRD row as edited when a save changes a seeded field.

``note_srd_edit`` compares the row with its saved copy just before a save. The flag is
sticky: a later edit back to the SRD text, an undo or a reseed never clears it.
``note_srd_values`` does the same for a save that writes several fields one by one: it
compares the new values with the row before the first save.
"""

import json

from character_options.srd_seed import NUMBER_FIELDS

RANGE_FIELDS = (
    "usual_height_min_in",
    "usual_height_max_in",
    "usual_weight_min_lb",
    "usual_weight_max_lb",
)

SEEDED_FIELDS = {
    "Subclass": ("name", "edition", "description"),
    "Species": (
        "name",
        "edition",
        "speed",
        "sizes",
        "speeds",
        *RANGE_FIELDS,
    ),
    "CharacterClass": ("name", "edition", "hit_die"),
    "Background": ("name", "edition"),
    "Feat": ("name", "category", "prerequisite", "repeatable", "description", "effects"),
    "Spell": (
        "name",
        "level",
        "school",
        "casting_time",
        "range",
        "verbal",
        "somatic",
        "material",
        "duration",
        "concentration",
        "ritual",
        "attack",
        "save_ability",
        "damage_dice",
        "damage_type",
        "description",
        "scaling_by",
        "scaling_table",
        "scaling_text",
    ),
    "OptionFeature": (
        "name",
        "level",
        "description",
        "effects",
        "resource",
        "restore_with",
        *NUMBER_FIELDS,
    ),
    "Item": (
        "name",
        "value_cp",
        "value_units",
        "unit_name",
        "is_stacked",
        "weight_hundredth_lb",
        "weight_units",
        "armor_base_ac",
        "armor_dex",
        "ac_bonus",
        "weapon_category",
        "damage_dice",
        "damage_type",
        "versatile_dice",
        "weapon_properties",
        "range_normal_ft",
        "range_long_ft",
        "mastery",
    ),
    "FeatureOption": ("name", "description", "effects"),
}


def _normal(value):
    """Return a value that compares equal for a save that changed nothing."""
    if isinstance(value, str):
        return value.replace("\r\n", "\n").strip()
    if isinstance(value, dict | list):
        return json.dumps(value, sort_keys=True)
    return value


def note_srd_edit(obj) -> bool:
    """Set ``obj.srd_edited`` when a seeded field differs from the saved row."""
    if obj.pk is None or not obj.is_srd or obj.srd_edited:
        return False
    fields = SEEDED_FIELDS[type(obj).__name__]
    saved = type(obj).objects.filter(pk=obj.pk).values(*fields).first()
    if saved is None:
        return False
    if any(_normal(saved[f]) != _normal(getattr(obj, f)) for f in fields):
        obj.srd_edited = True
        return True
    return False


def note_srd_values(obj, values: dict) -> bool:
    """Set ``obj.srd_edited`` when ``values`` change a seeded field. Call before saving."""
    if obj.pk is None or not obj.is_srd or obj.srd_edited:
        return False
    for field in SEEDED_FIELDS[type(obj).__name__]:
        if field in values and _normal(values[field]) != _normal(getattr(obj, field)):
            obj.srd_edited = True
            return True
    return False
