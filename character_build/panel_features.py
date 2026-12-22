"""Context for the features panel on the character sheet."""

from dataclasses import dataclass

from character_build import build, feature_numbers
from character_options import rules
from character_options.srd_credit import credits_for

KIND_LABELS = {
    "class": "Class",
    "subclass": "Subclass",
    "species": "Species",
    "background": "Background",
    "feat": "Feat",
}
CHOICE_LABELS = dict(rules.CHOICE_KINDS)
TIMING_LABELS = {"use": "Chosen at each use", "long_rest": "Chosen after each long rest"}
UNRESTRICTED_CHOICES = {
    "skill": "any skill",
    "tool": "any tool",
    "skill_tool": "any skill or tool",
    "expertise": "any skill you are proficient in",
}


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
    edition: str = ""
    slots: tuple = ()
    category_label: str = ""
    granted_by: str = ""
    level_label: str = ""
    uses_text: str = ""
    timing_text: str = ""
    level_text: str = ""
    subclass_line: str = ""
    srd_edited: bool = False
    source_kind: str = ""
    source_label: str = ""


def _pick_value(kind, pick):
    if kind in rules.KEY_CHOICE_KINDS:
        return rules.choice_key_label(pick.skill)
    if kind == "feat":
        return pick.feat.name if pick.feat else ""
    if kind == "option":
        return pick.option.name if pick.option else ""
    if kind == "subclass":
        return pick.subclass.name if pick.subclass else ""
    if kind == "mastery":
        return pick.value_text()
    return ""


def _slot_view(slot):
    label = CHOICE_LABELS.get(slot.feature.choice_kind, "")
    if slot.pick is None:
        return SlotView(label, "", "")
    return SlotView(label, _pick_value(slot.feature.choice_kind, slot.pick), slot.pick.note)


def _pick_srd_editions(pick):
    return [obj.edition for obj in (pick.feat, pick.subclass) if getattr(obj, "is_srd", False)]


def _source_label(row):
    kind = KIND_LABELS[row.source_kind]
    if row.source_kind == "feat" or not row.source_name:
        return kind
    return f"{row.source_name} ({kind})"


def _effective_level(view):
    if view.level is not None:
        return view.level
    return 1 if view.source_kind in ("species", "background") else None


def sort_features(views):
    """Sort by level, highest first, then name A to Z ignoring case. No level goes last."""

    def key(view):
        level = _effective_level(view)
        return (level is None, -(level or 0), view.name.casefold(), view.name, view.source_label)

    return sorted(views, key=key)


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


def _timing_text(feature):
    timing = TIMING_LABELS.get(feature.choice_timing)
    if not timing or feature.choice_kind not in rules.TIMED_CHOICE_KINDS:
        return ""
    if feature.choice_kind == "option":
        options = ", ".join(option.name for option in feature.active_options)
    elif feature.choice_from:
        options = ", ".join(rules.choice_key_label(key) for key in feature.choice_from)
    else:
        options = UNRESTRICTED_CHOICES[feature.choice_kind]
    return f"{timing}: {options}." if options else f"{timing}."


def _view(row, slots_of, state):
    if row.feat is not None:
        return FeatureView(
            name=row.name,
            level=row.level,
            description=row.description,
            is_srd=row.feat.is_srd,
            srd_edited=row.feat.srd_edited,
            edition=row.feat.edition,
            category_label=row.feat.get_category_display(),
            granted_by=row.source_name,
            level_label=f"Level {row.level}",
            source_kind="feat",
            source_label=_source_label(row),
        )
    slots = tuple(_slot_view(s) for s in slots_of.get(row.feature.pk, ()))
    numbers = feature_numbers.for_row(row, state)
    return FeatureView(
        subclass_line=_subclass_line(row.feature, state),
        name=row.name,
        level=row.level,
        description=row.description,
        is_srd=row.feature.is_srd,
        srd_edited=row.feature.srd_edited,
        edition=row.feature.edition,
        slots=slots,
        level_label=_level_label(row, state),
        uses_text=numbers.uses_text,
        timing_text=_timing_text(row.feature),
        level_text=numbers.level_text,
        source_kind=row.source_kind,
        source_label=_source_label(row),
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
    features = sort_features([_view(row, slots_of, state) for row in rows])
    editions = [f.edition for f in features if f.is_srd]
    for slot in state.slots:
        if slot.pick is not None:
            editions.extend(_pick_srd_editions(slot.pick))
    srd_credits = credits_for(editions)
    has_edits = any(f.srd_edited for f in features)
    for slot in state.slots:
        if slot.pick is not None:
            has_edits = has_edits or any(
                getattr(o, "is_srd", False) and o.srd_edited
                for o in (slot.pick.feat, slot.pick.subclass)
            )
    return {
        "srd_has_edits": has_edits,
        "features": features,
        "show_srd_credit": bool(srd_credits),
        "srd_credits": srd_credits,
    }
