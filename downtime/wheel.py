"""Wheel payload for a downtime result (D3). Pure geometry; no database writes."""

import math

COLOURS = [
    "var(--wm-shop-ocean-deep)",
    "var(--wm-shop-forest-deep)",
    "var(--wm-shop-ember-deep)",
    "var(--wm-shop-violet-deep)",
    "var(--wm-shop-parchment-deep)",
    "var(--wm-accent)",
    "var(--wm-info)",
    "var(--wm-success)",
    "var(--wm-warning)",
]
RADIUS = 100
SHORT_MAX = 12
LABEL_RADIUS = 62
NEUTRAL = "var(--wm-neutral)"


def label_font_size(n):
    """Return the label font size in SVG user units for n slices.

    The SVG viewBox is -110 -110 220 220, so 1 unit = 1/220 of the drawn
    wheel width. The circumference at the label radius is 2 * pi * 62.
    Target ~0.45 units per slice; clamp at 6 (the original fixed size).
    """
    if n <= 0:
        return 6
    size = round(0.45 * 2 * math.pi * LABEL_RADIUS / n, 2)
    return min(6, max(1, size))


def _point(angle):
    """Angle in degrees from 12 o'clock, clockwise."""
    rad = math.radians(angle)
    return RADIUS * math.sin(rad), -RADIUS * math.cos(rad)


def _path(start, end):
    if end - start >= 360:
        r = RADIUS
        return f"M 0 {-r} A {r} {r} 0 1 1 0 {r} A {r} {r} 0 1 1 0 {-r} Z"
    x1, y1 = _point(start)
    x2, y2 = _point(end)
    large = 1 if end - start > 180 else 0
    return f"M 0 0 L {x1:.2f} {y1:.2f} A {RADIUS} {RADIUS} 0 {large} 1 {x2:.2f} {y2:.2f} Z"


def _short(label):
    return label if len(label) <= SHORT_MAX else label[: SHORT_MAX - 1].rstrip() + "…"


def _colour_indexes(n):
    """Index into COLOURS for each of n slices, always 0..8.

    The palette wraps for long wheels, but the last slice never takes the
    colour of the first slice or of its neighbour, so no two adjacent slices
    (wrapping round) share a colour. For n <= 9 nothing changes.
    """
    indexes = [i % len(COLOURS) for i in range(n)]
    if n > 1:
        first = indexes[0]
        prev = indexes[-2]
        last = indexes[-1]
        if last == first or last == prev:
            for k in range(len(COLOURS)):
                if k not in (first, prev):
                    indexes[-1] = k
                    break
    return indexes


def wheel_payload(result):
    """Return the wheel for `result`, or None if the chosen entry is gone."""
    if result.entry_id is None:
        return None
    entry = result.entry
    entries = list(
        entry.outcome.entries.all() if entry.outcome_id else result.action.plain_entries()
    )
    ids = [e.pk for e in entries]
    if result.entry_id not in ids:
        return None
    total = sum(e.weight for e in entries)
    colour_indexes = _colour_indexes(len(entries))
    slices, start = [], 0.0
    for i, e in enumerate(entries):
        angle = e.weight * 360 / total
        end = 360.0 if i == len(entries) - 1 else start + angle
        mid = math.radians((start + end) / 2)
        secret = not e.shown
        slices.append(
            {
                "label": "?" if secret else e.label,
                "short": "?" if secret else _short(e.label),
                "weight": e.weight,
                "percent": round(e.weight * 100 / total, 1),
                "start": start,
                "end": end,
                "angle": angle,
                "colour_index": colour_indexes[i],
                "colour": NEUTRAL if secret else COLOURS[colour_indexes[i]],
                "secret": secret,
                "path": _path(start, end),
                "label_x": round(62 * math.sin(mid), 2),
                "label_y": round(-62 * math.cos(mid), 2),
                "label_rotate": round((start + end) / 2 - 90, 2),
            }
        )
        start = end
    chosen = ids.index(result.entry_id)
    n = len(slices)
    s = slices[chosen]
    return {
        "chosen": chosen,
        "final_rotation": round((-(s["start"] + s["end"]) / 2) % 360, 3),
        "slices": slices,
        "near_miss": {"prev": (chosen - 1) % n, "next": (chosen + 1) % n},
        "label_size": label_font_size(n),
    }
