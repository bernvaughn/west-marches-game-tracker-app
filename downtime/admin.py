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
    entries = list(result.action.entries.all())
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
        slices.append(
            {
                "label": e.label,
                "short": _short(e.label),
                "weight": e.weight,
                "percent": round(e.weight * 100 / total, 1),
                "start": start,
                "end": end,
                "angle": angle,
                "colour_index": colour_indexes[i],
                "colour": COLOURS[colour_indexes[i]],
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

"""

from django.contrib import admin

from .models import (
    DowntimeAction,
    DowntimeEntry,
    DowntimeEntryItem,
    DowntimePointEntry,
    DowntimePointRequest,
    DowntimeResult,
    AdventurePrompt,
    AdventureChoice,
    AdventureOutcome,
    AdventureRun,
    AdventureRunStep,
)


class ReadOnlyAdmin(admin.ModelAdmin):
    """Base admin that disables add, change, and delete."""

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(DowntimePointEntry)
class DowntimePointEntryAdmin(ReadOnlyAdmin):
    list_display = ["character", "delta", "kind", "date", "created_by"]
    list_filter = ["character__club", "kind"]
    search_fields = ["character__name", "note", "source"]
    date_hierarchy = "date"
    ordering = ["-date", "-id"]


@admin.register(DowntimeAction)
class DowntimeActionAdmin(admin.ModelAdmin):
    list_display = ["name", "club", "cost", "start_date", "end_date"]
    list_filter = ["club"]
    search_fields = ["name"]
    date_hierarchy = "start_date"
    ordering = ["name"]
    autocomplete_fields = ["club"]


@admin.register(DowntimeEntry)
class DowntimeEntryAdmin(admin.ModelAdmin):
    list_display = ["action", "label", "weight", "coins", "outcome", "shown", "order"]
    list_filter = ["action__club"]
    search_fields = ["label"]
    autocomplete_fields = ["action"]
    ordering = ["action", "order"]


@admin.register(DowntimeEntryItem)
class DowntimeEntryItemAdmin(admin.ModelAdmin):
    list_display = ["entry", "item", "quantity"]
    list_filter = ["entry__action__club"]
    search_fields = ["item__name"]
    autocomplete_fields = ["entry", "item"]
    ordering = ["entry", "id"]


@admin.register(DowntimeResult)
class DowntimeResultAdmin(ReadOnlyAdmin):
    list_display = ["character", "action", "entry", "created"]
    list_filter = ["character__club"]
    search_fields = ["character__name", "action__name"]
    date_hierarchy = "created"
    ordering = ["-created"]


@admin.register(DowntimePointRequest)
class DowntimePointRequestAdmin(admin.ModelAdmin):
    list_display = ["club", "requested_by", "points", "status", "created"]
    list_filter = ["club", "status"]
    search_fields = ["requested_by__user__email", "note"]
    date_hierarchy = "created"
    ordering = ["-created"]
    autocomplete_fields = ["club", "requested_by", "decided_by"]

    def get_readonly_fields(self, request, obj=None):
        base = list(super().get_readonly_fields(request, obj))
        if obj is not None:
            base += ["status", "decided_by", "decided_at"]
        return base

    def has_delete_permission(self, request, obj=None):
        if obj is None:
            return super().has_delete_permission(request, obj)
        return obj.status == DowntimePointRequest.Status.PENDING and super().has_delete_permission(
            request, obj
        )


# Register the new adventure models
@admin.register(AdventurePrompt)
class AdventurePromptAdmin(admin.ModelAdmin):
    list_display = ["action", "text", "order", "is_root"]
    list_filter = ["action__club", "is_root"]
    search_fields = ["text"]
    date_hierarchy = "order"
    ordering = ["order"]


@admin.register(AdventureChoice)
class AdventureChoiceAdmin(admin.ModelAdmin):
    list_display = ["prompt", "label", "hint", "order", "gate_kind"]
    list_filter = ["prompt__action__club", "gate_kind"]
    search_fields = ["label", "hint"]
    autocomplete_fields = ["prompt"]
    ordering = ["order"]


@admin.register(AdventureOutcome)
class AdventureOutcomeAdmin(admin.ModelAdmin):
    list_display = ["action", "text", "weight", "order"]
    list_filter = ["action__club"]
    search_fields = ["text"]
    date_hierarchy = "order"
    ordering = ["order"]


@admin.register(AdventureRun)
class AdventureRunAdmin(admin.ModelAdmin):
    list_display = ["character", "action", "current_prompt", "result", "created"]
    list_filter = ["character__club", "action"]
    search_fields = ["character__name", "action__name"]
    date_hierarchy = "created"
    ordering = ["-created"]


@admin.register(AdventureRunStep)
class AdventureRunStepAdmin(admin.ModelAdmin):
    list_display = ["run", "order", "prompt_text", "choice_label"]
    list_filter = ["run"]
    search_fields = ["prompt_text", "choice_label"]
    ordering = ["run", "order"]