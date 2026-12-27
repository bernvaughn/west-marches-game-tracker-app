"""Training grants and equipment checks for a saved or previewed build."""

from character_options.effects import TARGETS
from character_options.models import FeatureOption
from items import armor

from . import armor_training, attacks, numbers


def _rows(state, target):
    sources = {}
    for source, _effect, key in numbers.target_effects(state, target):
        if key is None:
            continue
        name = source.obj.name
        if isinstance(source.obj, FeatureOption):
            name = f"{source.feature.name}: {name}"
        sources.setdefault(key, {})[name] = None
    return [
        {"key": key, "label": label, "sources": list(sources[key])}
        for key, label in TARGETS[target].key_labels.items()
        if key in sources
    ]


class Training:
    """Share the sheet's training checks across the build and its inventory."""

    def __init__(self, character, state):
        self.state = state
        self.armor_keys = armor_training.training_keys(character, state)
        self.weapon_keys = attacks.weapon_training_keys(character, state)

    def as_dict(self):
        """List granted effects even when the sheet cannot judge missing training."""
        return {
            "armor_training": _rows(self.state, "armor_training"),
            "weapon_training": _rows(self.state, "weapon_training"),
            "training_known": self.armor_keys is not None,
        }

    def for_items(self, items):
        """Weapons can be known before the club loads armor data."""
        result = {}
        for item in items:
            if category := armor.category(item):
                result[item.pk] = None if self.armor_keys is None else category in self.armor_keys
            elif item.weapon_category:
                result[item.pk] = (
                    None if self.weapon_keys is None else attacks.covered(item, self.weapon_keys)
                )
        return result
