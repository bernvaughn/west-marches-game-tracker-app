"""Item grid: save many items at once, all or none, and build the rows the page shows."""

from dataclasses import dataclass, field

from django.db import transaction

from .enchanting import is_generated
from .models import Item
from .sheet_columns import (
    EDITABLE,
    EDITABLE_COLUMNS,
    GENERATED_REASON,
    apply_values,
    fingerprint,
    format_gp,
    format_lb,
    format_tags,
    parse_values,
)

GRID_PAGE_SIZE = 50
NOT_IN_CLUB = "This item is not in this club."


@dataclass(frozen=True)
class GridRow:
    id: int
    fp: str
    was: dict
    new: dict


@dataclass
class GridResult:
    saved: int = 0
    errors: dict = field(default_factory=dict)
    conflicts: dict = field(default_factory=dict)

    @property
    def ok(self):
        return not self.errors and not self.conflicts


def rows_from_post(post):
    """Read the grid fields. Raise ``ValueError`` for a malformed post."""
    rows = []
    seen = set()
    for raw in post.getlist("row"):
        pk = int(raw)
        if pk in seen:
            continue
        seen.add(pk)
        try:
            rows.append(
                GridRow(
                    id=pk,
                    fp=post[f"{pk}-fp"],
                    was={f: post[f"{pk}-{f}-was"] for f in EDITABLE},
                    new={f: post[f"{pk}-{f}"] for f in EDITABLE},
                )
            )
        except KeyError as exc:
            raise ValueError(str(exc)) from exc
    return rows


def _changed_fields(row):
    return [f for f in EDITABLE if row.new[f].strip() != row.was[f].strip()]


def saved_values(item):
    """The editable values of ``item`` as the grid shows them."""
    return {
        "value": format_gp(item.value_cp),
        "weight": format_lb(item.weight_hundredth_lb),
        "rarity": item.rarity,
        "tags": format_tags(item.sorted_tags),
        "armor_base_ac": "" if item.armor_base_ac is None else str(item.armor_base_ac),
        "armor_dex": item.armor_dex,
        "ac_bonus": "" if item.ac_bonus is None else str(item.ac_bonus),
    }


def save_grid(club, rows):
    """Save every changed row, or none. Return a ``GridResult``."""
    changed = [(row, fields) for row in rows if (fields := _changed_fields(row))]
    if not changed:
        return GridResult()
    result = GridResult()
    parsed = []
    with transaction.atomic():
        locked = (
            Item.objects.select_for_update()
            .filter(club=club, pk__in=[row.id for row, _ in changed])
            .order_by("pk")
            .prefetch_related("tags")
        )
        items = {item.pk: item for item in locked}
        for row, fields in changed:
            item = items.get(row.id)
            if item is None:
                result.errors[(row.id, None)] = NOT_IN_CLUB
            elif is_generated(item):
                result.errors[(row.id, None)] = GENERATED_REASON
            elif fingerprint(item) != row.fp:
                result.conflicts[row.id] = {"fp": fingerprint(item), "values": saved_values(item)}
            else:
                cells = {EDITABLE_COLUMNS[f]: row.new[f] for f in fields}
                values, errors = parse_values(club, cells, item)
                for name, message in errors.items():
                    result.errors[(row.id, name)] = message
                parsed.append((item, values))
        if not result.ok:
            return result
        for item, values in parsed:
            apply_values(item, values)
        result.saved = len(parsed)
    return result


def bundle_text(item, units):
    """Return "per 20 arrows" for a bundle price or weight, or an empty string."""
    if units == 1 and not item.is_stacked:
        return ""
    name = item.unit_name or "units"
    if units != 1 and len(name) > 3:
        name += "s"
    return f"per {units:,} {name}"


def grid_rows(items, posted=None, result=None):
    """Build one dict per item for the template."""
    posted = {row.id: row for row in posted or []}
    result = result or GridResult()
    rows = []
    for item in items:
        saved = saved_values(item)
        generated = is_generated(item)
        row = {
            "item": item,
            "generated": generated,
            "fp": fingerprint(item),
            "cells": saved,
            "was": saved,
            "errors": {},
            "row_error": result.errors.get((item.pk, None), ""),
            "conflict": None,
            "value_bundle": bundle_text(item, item.value_units),
            "weight_bundle": bundle_text(item, item.weight_units),
        }
        post = posted.get(item.pk)
        if post is not None and not generated:
            row["fp"], row["was"], row["cells"] = post.fp, post.was, post.new
            conflict = result.conflicts.get(item.pk)
            if conflict:
                row["conflict"] = conflict
                row["fp"] = conflict["fp"]
        row["errors"] = {f: msg for (pk, f), msg in result.errors.items() if pk == item.pk and f}
        rows.append(row)
    return rows


def error_summary(rows):
    """List ``(anchor id, item name, message)`` for every error in ``rows``."""
    summary = []
    for row in rows:
        pk, name = row["item"].pk, row["item"].name
        if row["row_error"]:
            summary.append((f"row-{pk}", name, row["row_error"]))
        for fld in EDITABLE:
            if fld in row["errors"]:
                summary.append((f"cell-{pk}-{fld}", name, row["errors"][fld]))
    return summary
