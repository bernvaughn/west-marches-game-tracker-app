"""The tracker reader: turns a loaded character build into header, reference and boxes.

The table sheet renders a live ``Tracker``. A play copy stores ``snapshot(tracker)``.
"""

import re
from dataclasses import asdict, dataclass, field

from accounts.dashboard_providers import is_consumable
from character_ac import unworn
from character_build import build as build_module
from character_build import choices, numbers
from character_build import feature_numbers as build_feature_numbers
from character_build.attacks import attack_rows
from character_options import feature_numbers, movement, rules
from character_options.editions import club_edition
from core import request_memo
from items.models import Item
from ledger import services as ledger_services
from player_characters.sheet import ability_modifier, format_modifier
from spells import casting, grants, picks

SNAPSHOT_VERSION = 2
ITEM_COUNT_MAX = 30
_ORDINALS = {1: "1st", 2: "2nd", 3: "3rd"}
_RECHARGE_ORDER = {
    "short": 0,
    "short_or_long": 1,
    "short_one": 2,
    "long": 3,
    "long_dice": 4,
    "dawn": 5,
    "": 6,
}


@dataclass(frozen=True)
class Box:
    """One group of circles. ``count`` is how many there are."""

    key: str
    kind: str
    label: str
    count: int
    recharge: str
    group: str
    detail: str = ""
    item_id: int | None = None
    level: int = 0
    restore_with: dict = field(default_factory=dict)
    resource: str = ""
    die: str = ""
    temp_hp: int = 0
    recharge_dice: str = ""


@dataclass(frozen=True)
class SpellRow:
    """One spell pick shown on the play copy and the table sheet."""

    spell_id: int
    name: str
    level: int
    source_key: str = ""
    source: str = ""
    concentration: bool = False
    ritual: bool = False
    own: str = ""
    always: bool = False


@dataclass(frozen=True)
class Tracker:
    header: dict
    reference: dict
    max_hp: int | None
    boxes: tuple = field(default_factory=tuple)
    edition: str = ""
    spells: tuple = field(default_factory=tuple)
    states: tuple = field(default_factory=tuple)
    picks: tuple = field(default_factory=tuple)
    attacks: tuple = field(default_factory=tuple)

    @classmethod
    def from_snapshot(cls, data):
        return cls(
            header=dict(data.get("header", {})),
            reference=dict(data.get("reference", {})),
            max_hp=data.get("max_hp"),
            boxes=tuple(Box(**b) for b in data.get("boxes", [])),
            edition=data.get("edition", ""),
            spells=tuple(SpellRow(**r) for r in data.get("spells", [])),
            states=tuple(data.get("states", [])),
            picks=tuple(data.get("picks", [])),
            attacks=tuple(data.get("attacks", [])),
        )


def snapshot(tracker):
    """Return the tracker as plain JSON types."""
    return {
        "version": SNAPSHOT_VERSION,
        "edition": tracker.edition,
        "header": dict(tracker.header),
        "max_hp": tracker.max_hp,
        "reference": tracker.reference,
        "boxes": [asdict(b) for b in tracker.boxes],
        "spells": [asdict(r) for r in tracker.spells],
        "states": [dict(s) for s in tracker.states],
        "picks": [dict(p) for p in tracker.picks],
        "attacks": [dict(row) for row in tracker.attacks],
    }


def _ordinal(n):
    return _ORDINALS.get(n, f"{n}th")


def spell_levels(tracker):
    """Return ``([(title, rows)], show_source)``: the spells grouped by level."""
    groups = {}
    for row in tracker.spells:
        groups.setdefault(row.level, []).append(row)
    levels = [("Cantrips" if n == 0 else f"{_ordinal(n)} level", groups[n]) for n in sorted(groups)]
    show_source = len({r.source_key for r in tracker.spells}) > 1
    return levels, show_source


def _spell_rows(character, state, shown):
    """Return a row for each pick of a current casting source."""
    by_key = {s.key: s for s in casting.sources(character, build=state)}
    selected = {
        (pick.source_key, pick.spell_id): (pick.spell, False)
        for pick in picks.for_character(character)
        if pick.source_key in by_key
    }
    selected.update(
        {
            (grant.source_key, grant.spell.pk): (grant.spell, True)
            for grant in grants.for_character(character, build=state)
            if grant.always_prepared and grant.source_key in by_key
        }
    )
    rows = [
        SpellRow(
            spell.pk,
            spell.name,
            spell.level,
            source_key,
            by_key[source_key].label,
            bool(spell.concentration),
            bool(spell.ritual),
            casting.own_number(spell, by_key[source_key], shown),
            always=always,
        )
        for (source_key, _), (spell, always) in selected.items()
    ]
    return sorted(rows, key=lambda r: (r.level, r.name.lower(), r.source))


def _hit_dice(state):
    totals = {}
    for row in state.levels:
        die = row.character_class.hit_die
        if die:
            totals[die] = totals.get(die, 0) + row.level
    return [
        Box(f"hd-d{die}", "hit_dice", f"d{die}", totals[die], "hit_dice", "hit_dice")
        for die in sorted(totals, reverse=True)
    ]


def _slot_boxes(character, state, shown):
    boxes = []
    for n in range(1, 10):
        number = shown.get(("spell_slots", str(n)))
        if number is not None and number.total and number.total > 0:
            boxes.append(
                Box(
                    f"slot-{n}",
                    "spell_slot",
                    f"{_ordinal(n)} level",
                    number.total,
                    "long",
                    "spell_slots",
                    level=n,
                )
            )
    pact_number = shown.get(("pact_slots", ""))
    if pact_number is not None and pact_number.total and pact_number.total > 0:
        pact = casting.slots(character, build=state).pact
        if pact is not None:
            boxes.append(
                Box(
                    "pact",
                    "pact_slot",
                    f"Pact Magic, {_ordinal(pact[1])} level",
                    pact_number.total,
                    "short",
                    "pact",
                    level=pact[1],
                )
            )
    return boxes


def _dice(feature, level):
    if feature.uses_kind != "table":
        return None
    table = feature.level_table or {}
    columns = table.get("columns", [])
    if len(columns) < 2:
        return None
    row = feature_numbers.level_row(table, level)
    if row is None or len(row["values"]) != len(columns):
        return None
    die = row["values"][1].strip().lower()
    if not re.fullmatch(r"d[0-9]{1,3}", die):
        return None
    detail = feature_numbers.level_row_text(table, row)
    recharge = feature_numbers.recharge_text(feature)
    if recharge:
        detail += f", {recharge}"
    return detail, die


def _feature_boxes(character, state):
    bonus = build_module.proficiency_bonus(state.total)
    scores = numbers.ability_scores(character, build=state)
    boxes = []
    for row in build_module.active_features(character, build=state):
        feature = row.feature
        if feature is None:
            continue
        level = build_feature_numbers.feature_level(row, state)
        uses = feature_numbers.uses_value(feature, bonus, scores, level=level)
        if not uses or uses < 1:
            continue
        dice = _dice(feature, level)
        if dice:
            detail, die = dice
        else:
            detail = feature_numbers.uses_line(feature, bonus, scores, level=level)
            die = ""
        boxes.append(
            Box(
                f"feature-{feature.pk}",
                "feature_use",
                row.name,
                uses,
                feature.recharge,
                "features",
                detail,
                restore_with=dict(feature.restore_with or {}),
                resource=feature.resource,
                die=die,
                temp_hp=build_feature_numbers.temp_hp_gain(feature, bonus)[0],
                recharge_dice=feature.recharge_dice if feature.recharge == "long_dice" else "",
            )
        )
    boxes.sort(key=lambda b: _RECHARGE_ORDER.get(b.recharge, 6))
    return boxes


def _item_boxes(character):
    held = ledger_services.item_quantities(character)
    if not held:
        return []
    items = request_memo.memo(
        ("play_tracker_items", character.pk),
        lambda: list(Item.objects.filter(pk__in=list(held)).prefetch_related("tags")),
    )
    boxes = [
        Box(
            f"item-{item.pk}",
            "item_use",
            item.name,
            min(held[item.pk], ITEM_COUNT_MAX),
            "",
            "items",
            item_id=item.pk,
        )
        for item in items
        if held.get(item.pk, 0) > 0 and is_consumable(item)
    ]
    return sorted(boxes, key=lambda b: b.label.lower())


def _deltas(before, after):
    """Return a delta for each number whose total moves or whose advantage turns on."""
    found = []
    for (target, key), number in after.items():
        old = before.get((target, key))
        if old is None:
            continue
        if number.total is not None and old.total is not None and number.total != old.total:
            found.append({"target": target, "key": key, "amount": number.total - old.total})
        if number.advantage and not old.advantage:
            found.append({"target": target, "key": key, "advantage": True})
    return found


def _states(character, state, shown, boxes):
    """Return one entry for each active feature that has a state name."""
    box_keys = {b.key for b in boxes}
    found = []
    for feature in state.features:
        if not feature.state_name:
            continue
        key = f"state-{feature.pk}"
        box = f"feature-{feature.pk}"
        after = numbers.numbers_with(character, build=state, on={key})
        found.append(
            {
                "key": key,
                "label": feature.state_name,
                "feature": box,
                "box": box if box in box_keys else "",
                "deltas": _deltas(shown, after),
            }
        )
    return found


def _picks(character, state, shown):
    """Return one entry for each active feature whose pick is made at use or long rest."""
    found = []
    for feature in state.features:
        if feature.choice_timing not in ("use", "long_rest") or not feature.choice_kind:
            continue
        base = shown
        if feature.state_name:
            base = numbers.numbers_with(character, build=state, on={f"state-{feature.pk}"})
        options = []
        for value in choices.allowed_values(character, feature, build=state):
            deltas = []
            if feature.choice_kind != "tool" and value.key not in rules.TOOL_KEYS:
                after = numbers.numbers_with(
                    character,
                    build=state,
                    on={f"state-{feature.pk}"} if feature.state_name else (),
                    pick=(feature, value.value),
                )
                deltas = _deltas(base, after)
            options.append({"key": value.key, "label": value.label, "deltas": deltas})
        found.append(
            {
                "feature": f"feature-{feature.pk}",
                "label": feature.name,
                "timing": feature.choice_timing,
                "options": options,
            }
        )
    return found


def _reference(character, state, shown):
    abilities = []
    scores = {}
    for key, _short, label in rules.ABILITIES:
        score = _total(shown.get(("ability", key)))
        scores[key] = score
        abilities.append(
            {
                "key": key,
                "label": label,
                "score": score,
                "modifier": format_modifier(ability_modifier(score)),
            }
        )
    species = character.species_option
    size = movement.character_size(character)
    speeds = movement.speed_rows(species) if species else []
    walk = _total(shown.get(("speed", "")))
    features = []
    active = []
    for row in build_module.active_features(character, build=state):
        level_text = ""
        if row.feature is not None and (row.feature.level_table or row.feature.formulas):
            level_text = build_feature_numbers.for_row(row, state, scores=scores).level_text
            if level_text:
                features.append({"name": row.name, "text": level_text})
        entry = row.feature if row.feature is not None else row.feat
        active.append(
            {
                "kind": "feature" if row.feature is not None else "feat",
                "id": entry.pk,
                "name": row.name,
                "group": row.source_kind,
                "source": row.source_name,
                "numbers": level_text,
            }
        )
    return {
        "ac": shown[("ac", "")].total,
        "no_armour_worn": request_memo.memo(
            ("no_armour_worn", character.pk), lambda: bool(unworn.unworn_gear(character))
        ),
        "initiative": format_modifier(shown[("initiative", "")].total),
        "passive_perception": shown[("passive_perception", "")].total,
        "speed": walk,
        "size": None if size["needs_pick"] else size["text"] or None,
        "speeds": [
            {"label": row["label"], "feet": walk if row["equals_walk"] else row["feet"]}
            for row in speeds
        ],
        "abilities": abilities,
        "features": features,
        "active_features": active,
        "masteries": [
            {"weapon": slot.pick.weapon.name, "property": slot.pick.weapon.get_mastery_display()}
            for slot in state.slots
            if slot.feature.choice_kind == "mastery" and slot.pick and slot.pick.weapon_id
        ],
        "saves": [
            {"label": r.label, "modifier": r.modifier_text, "proficient": r.proficient}
            for r in build_module.save_rows(character, build=state)
        ],
        "skills": [
            {"label": r.label, "modifier": r.modifier_text, "proficient": r.proficient}
            for r in build_module.skill_rows(character, build=state)
        ],
        "tools": [{"label": r.label} for r in build_module.tool_rows(character, build=state)],
        "casting": [
            {
                "label": s.label,
                "attack": _signed(shown.get(("spell_attack", s.key))),
                "dc": _total(shown.get(("spell_dc", s.key))),
            }
            for s in casting.sources(character, build=state)
        ],
    }


def _total(number):
    return None if number is None else number.total


def _signed(number):
    return format_modifier(_total(number))


def tracker_for(character, *, build=None):
    """Return the ``Tracker`` of a character from the request's build."""
    state = build or build_module.load_build(character)
    shown = numbers.sheet_numbers(character, build=state)
    owner = character.owner
    boxes = _hit_dice(state) + _slot_boxes(character, state, shown)
    boxes += _feature_boxes(character, state) + _item_boxes(character)
    attacks = (
        request_memo.memo(
            ("tracker_attack_rows", character.pk),
            lambda: attack_rows(character, build=state),
        )
        if build is None
        else attack_rows(character, build=state)
    )
    return Tracker(
        header={
            "name": character.name,
            "player": str(owner.user) if owner is not None else "",
            "class_line": character.class_summary,
            "level": state.total,
        },
        reference=_reference(character, state, shown),
        max_hp=shown[("max_hp", "")].total,
        boxes=tuple(boxes),
        edition=character.rules_edition or club_edition(character.club),
        spells=tuple(_spell_rows(character, state, shown)),
        states=tuple(_states(character, state, shown, boxes)),
        picks=tuple(_picks(character, state, shown)),
        attacks=tuple(row.as_dict() for row in attacks),
    )
