"""Shared helpers for the table sheet pages: the print stamp and the template context."""

from django.utils import timezone

from player_characters.models import Character

from .tracker import spell_levels

FEATURE_GROUPS = (
    ("Short rest", ("short", "short_or_long")),
    ("Long rest", ("long",)),
    ("Dawn", ("dawn",)),
    ("No recharge", ("",)),
)


def mark_printed(*characters):
    """Stamp ``last_printed_at`` on every given character."""
    pks = [c.pk for c in characters]
    if pks:
        Character.objects.filter(pk__in=pks).update(last_printed_at=timezone.now())


def _row(box):
    detail = "short or long" if box.recharge == "short_or_long" else box.detail
    return {"label": box.label, "detail": detail, "count": box.count, "circles": range(box.count)}


def sheet_context(tracker, printed_on):
    """Return the ``sheet`` the ``_table_sheet.html`` partial renders."""
    boxes = tracker.boxes
    feature_boxes = [b for b in boxes if b.group == "features"]
    groups = []
    for label, recharges in FEATURE_GROUPS:
        rows = [_row(b) for b in feature_boxes if b.recharge in recharges]
        if rows:
            groups.append((label, rows))
    levels, show_source = spell_levels(tracker)
    pact = next((b for b in boxes if b.group == "pact"), None)
    return {
        "tracker": tracker,
        "header": tracker.header,
        "reference": tracker.reference,
        "printed_on": printed_on,
        "max_hp": tracker.max_hp,
        "hit_dice": [_row(b) for b in boxes if b.group == "hit_dice"],
        "slots": [_row(b) for b in boxes if b.group == "spell_slots"],
        "pact": _row(pact) if pact else None,
        "spell_levels": levels,
        "spell_show_source": show_source,
        "feature_groups": groups,
        "items": [_row(b) for b in boxes if b.group == "items"],
        "death": range(3),
        "condition_lines": range(3),
        "note_lines": range(8),
    }
