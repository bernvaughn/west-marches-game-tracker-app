"""Context for the features panel on the character sheet."""

from dataclasses import dataclass

from character_build import build, feature_numbers
from character_options import rules
from items.spell_scrolls import SRD_LICENSE_URL, SRD_SOURCE_URL

KIND_LABELS = {
    "class": "Class",
    "subclass": "Subclass",
    "species": "Species",
    "background": "Background",
    "feat": "Feats",
}
CHOICE_LABELS = dict(rules.CHOICE_KINDS)


@dataclass(frozen=True)
class SlotView:
    """One choice slot of a feature: its kind, the picked value and the note."""

    kind_label: str
    value: str
    note: str


@dataclass(frozen=True)
class FeatureView:
    """One feature or feat as the panel shows it."""

    name: str
    level: int
    description: str
    is_srd: bool
    slots: tuple = ()
    category_label: str = ""
    granted_by: str = ""
    level_label: str = ""
    uses_text: str = ""
    level_text: str = ""
    subclass_line: str = ""


@dataclass(frozen=True)
class Group:
    """Features that share a source."""

    title: str
    kind_label: str
    features: list


def _pick_value(kind, pick):
    if kind in ("skill", "expertise"):
        return rules.skill_label(pick.skill)
    if kind == "feat":
        return pick.feat.name if pick.feat else ""
    if kind == "option":
        return pick.option.name if pick.option else ""
    if kind == "subclass":
        return pick.subclass.name if pick.subclass else ""
    return ""


def _slot_view(slot):
    label = CHOICE_LABELS.get(slot.feature.choice_kind, "")
    if slot.pick is None:
        return SlotView(label, "", "")
    return SlotView(label, _pick_value(slot.feature.choice_kind, slot.pick), slot.pick.note)


def _pick_is_srd(pick):
    return any(getattr(obj, "is_srd", False) for obj in (pick.feat, pick.subclass))


def _group_key(row):
    if row.source_kind == "feat":
        return ("feat", None)
    feature = row.feature
    source = {
        "class": feature.character_class_id,
        "subclass": feature.subclass_id,
        "species": feature.species_id,
        "background": feature.background_id,
    }[row.source_kind]
    return (row.source_kind, source)


def _group_title(row, state):
    if row.source_kind == "feat":
        return KIND_LABELS["feat"]
    if row.source_kind == "class":
        class_id = row.feature.character_class_id
        level = next((cl.level for cl in state.levels if cl.character_class.pk == class_id), None)
        return f"{row.source_name}, level {level}" if level else row.source_name
    return row.source_name


def _level_label(row, state):
    """Return ``Wizard level 2`` for a class row of a multiclass character, else ``Level 2``."""
    if len(state.levels) > 1 and row.feature is not None:
        feature = row.feature
        class_id = feature.character_class_id
        if class_id is None and feature.subclass_id is not None:
            class_id = feature.subclass.character_class_id
        for cl in state.levels:
            if cl.character_class.pk == class_id:
                return f"{cl.character_class.name} level {row.level}"
    return f"Level {row.level}"


def _subclass_line(feature, state):
    """Return the live list of the club's active subclasses for a subclass choice."""
    if feature.choice_kind != "subclass" or feature.character_class_id is None:
        return ""
    names = [s.name for s in state.subclasses.get(feature.character_class_id, ())]
    if names:
        return "Subclasses in your club: " + ", ".join(names) + "."
    return (
        f"Your club has no {feature.character_class.name} subclass yet. "
        "Ask your club admin to add one."
    )


def _view(row, slots_of, state):
    if row.feat is not None:
        return FeatureView(
            name=row.name,
            level=row.level,
            description=row.description,
            is_srd=row.feat.is_srd,
            category_label=row.feat.get_category_display(),
            granted_by=row.source_name,
            level_label=f"Level {row.level}",
        )
    slots = tuple(_slot_view(s) for s in slots_of.get(row.feature.pk, ()))
    numbers = feature_numbers.for_row(row, state)
    return FeatureView(
        subclass_line=_subclass_line(row.feature, state),
        name=row.name,
        level=row.level,
        description=row.description,
        is_srd=row.feature.is_srd,
        slots=slots,
        level_label=_level_label(row, state),
        uses_text=numbers.uses_text,
        level_text=numbers.level_text,
    )


def context(request, character):
    """Return the template context for _panel_features.html, or None to render nothing."""
    state = build.load_build(character)
    rows = build.active_features(character, build=state)
    if not rows:
        return None
    slots_of = {}
    for slot in state.slots:
        slots_of.setdefault(slot.feature.pk, []).append(slot)
    groups = {}
    for row in rows:
        key = _group_key(row)
        if key not in groups:
            groups[key] = Group(_group_title(row, state), KIND_LABELS[row.source_kind], [])
        groups[key].features.append(_view(row, slots_of, state))
    show_srd = any(f.is_srd for g in groups.values() for f in g.features) or any(
        _pick_is_srd(s.pick) for s in state.slots if s.pick is not None
    )
    return {
        "groups": list(groups.values()),
        "show_srd_credit": show_srd,
        "srd_source_url": SRD_SOURCE_URL,
        "srd_license_url": SRD_LICENSE_URL,
    }
