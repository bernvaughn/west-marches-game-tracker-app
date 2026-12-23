"""The deck: one card for each feature that has a choice."""

from dataclasses import dataclass

from . import choices
from .build import SOURCE_ORDER, _source, load_build
from .option_cards import first_sentence


def ordered(state, items):
    return sorted(items, key=lambda i: (heading(i.feature, state)[0], sort_key(i)))


def sort_key(item):
    f = item.feature
    return (f.level, SOURCE_ORDER[_source(f)[0]], f.sort_order, f.name, item.slot)


def class_id(feature):
    if feature.character_class_id is not None:
        return feature.character_class_id
    if feature.subclass_id is not None:
        return feature.subclass.character_class_id
    return None


def heading(feature, state):
    """Return (group key, anchor, heading) for a feature.

    A character with one class keeps ``Level N``. With more than one class, class and
    subclass features group by class level ("Wizard level 2"); species and background
    features group by total level.
    """
    if len(state.levels) > 1:
        cid = class_id(feature)
        for position, cl in enumerate(state.levels):
            if cl.character_class.pk == cid:
                return (
                    (0, position, feature.level),
                    f"choices-class-{cid}-level-{feature.level}",
                    f"{cl.character_class.name} level {feature.level}",
                )
        return (
            (1, 0, feature.level),
            f"choices-level-{feature.level}",
            f"Level {feature.level}",
        )
    return (
        (0, 0, feature.level),
        f"choices-level-{feature.level}",
        f"Level {feature.level}",
    )


@dataclass(frozen=True)
class DeckCard:
    """One feature with all its slots, and where it stands."""

    feature: object
    slots: tuple
    open_slots: tuple
    pending_parts: tuple
    state: str
    source_name: str
    plain_line: str
    pick_count: int


def build_deck(character, build=None):
    """Return the deck cards: open first, then set aside, then done."""
    state = build or load_build(character)
    open_items, waiting_items = choices.split_pending(character, build=state)
    waiting_ids = {id(i) for i in waiting_items}
    features, slots, pending = {}, {}, {}
    for s in state.slots:
        if s.pick is not None or s.pickable:
            features[s.feature.pk] = s.feature
            slots.setdefault(s.feature.pk, []).append(s)
    for item in (*open_items, *waiting_items):
        features[item.feature.pk] = item.feature
        pending.setdefault(item.feature.pk, []).append(item)
    for f in state.features:
        if f.pk in state.parts_slots:
            features[f.pk] = f
    cards = []
    for pk, feature in features.items():
        mine = tuple(slots.get(pk, ()))
        items = pending.get(pk, [])
        if not items:
            card_state = "done"
        elif all(id(i) in waiting_ids for i in items):
            card_state = "aside"
        else:
            card_state = "open"
        parts = tuple(i for i in items if not hasattr(i, "pickable"))
        rank = {"open": 0, "aside": 1, "done": 2}[card_state]
        keyed = items or list(mine)
        order = (
            min((heading(i.feature, state)[0], sort_key(i)) for i in keyed)
            if keyed
            else (
                heading(feature, state)[0],
                (feature.level, 0, feature.sort_order, feature.name, 0),
            )
        )
        source = _source(feature)[1]
        cards.append(
            (
                (rank, order),
                DeckCard(
                    feature=feature,
                    slots=mine,
                    open_slots=tuple(s for s in mine if s.pick is None),
                    pending_parts=parts,
                    state=card_state,
                    source_name=source.name if source is not None else "",
                    plain_line=feature.plain_line or first_sentence(feature.description),
                    pick_count=len(mine),
                ),
            )
        )
    cards.sort(key=lambda c: c[0])
    return [c for _, c in cards]
