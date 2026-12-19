"""Compare a play copy's locked snapshot with today's sheet. Read only."""

from play_tracker.tracker import Tracker, tracker_for

_KINDS = ("hit_dice", "spell_slot", "pact_slot", "feature_use")


def _none(value):
    return "none" if value is None else value


def _box_lines(old, new):
    old_boxes = {b.key: b for b in old.boxes if b.kind in _KINDS}
    new_boxes = {b.key: b for b in new.boxes if b.kind in _KINDS}
    keys = list(new_boxes) + [k for k in old_boxes if k not in new_boxes]
    lines = []
    for key in keys:
        before, after = old_boxes.get(key), new_boxes.get(key)
        old_count = before.count if before else 0
        new_count = after.count if after else 0
        box = after or before
        if box.kind == "pact_slot" and before and after and before.label != after.label:
            lines.append(f"{before.label} {old_count} → {after.label} {new_count}")
        elif old_count != new_count:
            label = box.label
            if box.kind == "hit_dice":
                label = f"Hit dice {label}"
            elif box.kind == "spell_slot":
                label = f"{label} slots"
            elif box.kind == "feature_use":
                label = f"{label} uses"
            else:
                label = f"{label} slots"
            lines.append(f"{label} {old_count} → {new_count}")
    return lines


def changes(copy, *, tracker=None):
    """Return plain lines naming what moved on the sheet since the copy started."""
    old = Tracker.from_snapshot(copy.snapshot)
    new = tracker or tracker_for(copy.character)
    lines = []
    old_level, new_level = old.header.get("level"), new.header.get("level")
    if old_level != new_level:
        lines.append(f"Level {_none(old_level)} → {_none(new_level)}")
    if old.max_hp != new.max_hp:
        lines.append(f"Max HP {_none(old.max_hp)} → {_none(new.max_hp)}")
    return lines + _box_lines(old, new)
