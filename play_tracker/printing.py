"""Shared helpers for the table sheet pages: the print stamp and the template context."""

from math import ceil

from django.utils import timezone

from character_build import build as build_module
from core.formatting import format_modifier
from player_characters.models import Character
from player_characters.sheet import coin_summary, inventory_rows

from .tracker import spell_levels

PAGE_ONE_ROWS = 22
# Rows that fit on one flowing page at Letter, the shorter paper.
MORE_FEATURE_CAPACITY = 40
INVENTORY_CAPACITY = 30
SPELL_CAPACITY = 40
MIN_BLANK_ITEM_ROWS = 3
# Inventory rows a printed page holds: first page with coins, first page without, later pages.
# Measured from Chromium PDFs at the 0.4in print margin.
INVENTORY_ROWS = {"Letter": (25, 28, 31), "A4": (27, 30, 33)}

FEATURE_GROUPS = (
    ("Short rest", ("short", "short_or_long", "short_one")),
    ("Long rest", ("long", "long_dice")),
    ("Dawn", ("dawn",)),
    ("No recharge", ("",)),
)


FEATURE_DETAILS = {
    "short_or_long": "short or long",
    "short_one": "one on short, all on long",
}


def mark_printed(*characters):
    """Stamp ``last_printed_at`` on every given character."""
    pks = [c.pk for c in characters]
    if pks:
        Character.objects.filter(pk__in=pks).update(last_printed_at=timezone.now())


NOTE_LINES = 5
MIN_NOTE_LINES = 2
MAX_PULL_BACK_LINES = 2


def _row(box):
    detail = FEATURE_DETAILS.get(box.recharge, box.detail)
    return {"label": box.label, "detail": detail, "count": box.count, "circles": range(box.count)}


def _row_cost(row):
    # Allow for wrapped names, detail and a separate line of circles.
    text_length = len(row["label"]) + len(row["detail"])
    return 1 + (text_length - 1) // 22 + (row["count"] + 9) // 10


def _feature_pages(groups, budget):
    first, more = [], []
    for label, rows in groups:
        budget -= 1  # Group heading.
        split = 0
        for row in rows:
            cost = _row_cost(row)
            if cost > budget:
                budget = 0
                break
            budget -= cost
            split += 1
        if split:
            first.append((label, rows[:split]))
        if split < len(rows):
            more.append((label, rows[split:]))
    return first, more


def _pull_back_overflow(first, more):
    """Move a one or two line overflow back to page 1 and take Notes lines away for it."""
    # A row costs one line here: the _row_cost estimate is high and Chromium fits the rows.
    lines = sum(len(rows) for _, rows in more)
    lines += sum(1 for label, _ in more if label not in {g[0] for g in first})
    if not more or lines > MAX_PULL_BACK_LINES:
        return first, more, NOTE_LINES
    merged = {label: list(rows) for label, rows in first}
    for label, rows in more:
        merged.setdefault(label, []).extend(rows)
    return list(merged.items()), [], max(MIN_NOTE_LINES, NOTE_LINES - lines)


def _attack_cost(attacks):
    """Lines that the Attacks block takes on page 1 (22 characters a line)."""
    if not attacks:
        return 0
    cost = 1  # Heading.
    for attack in attacks:
        head = "".join(attack[k] for k in ("name", "bonus_text", "damage", "versatile_damage"))
        cost += 1 + (len(head) - 1) // 22
        properties = attack["properties"]
        if properties:
            cost += 1 + (len(properties) - 1) // 22
    return cost


def _inventory(character, boxes):
    if character is None:
        return [
            {"name": box.label, "owned": box.count, "circles": range(box.count)} for box in boxes
        ]
    uses = {box.item_id: range(box.count) for box in boxes}
    return [
        {"name": row.item.name, "owned": row.owned, "circles": uses.get(row.item.pk, ())}
        for row in inventory_rows(character)
    ]


def _blank_item_rows(inventory, coins):
    """Count blank rows that fill the last inventory page on Letter and A4, at least 3."""
    used = sum(2 if len(row["name"]) > 60 or len(row["circles"]) > 20 else 1 for row in inventory)
    free = []
    for with_coins, first_without, later in INVENTORY_ROWS.values():
        capacity = with_coins if coins else first_without
        while capacity < used:
            capacity += later
        free.append(capacity - used)
    return range(max(MIN_BLANK_ITEM_ROWS, min(free) - 1))


def _spell_groups(levels, slots):
    rows_by_title = dict(levels)
    slots_by_level = {int(box.key.removeprefix("slot-")): box for box in slots}
    titles = {rows[0].level: title for title, rows in levels}
    titles.update({level: box.label for level, box in slots_by_level.items()})
    return [
        {
            "title": title,
            "rows": rows_by_title.get(title, ()),
            "circles": range(slots_by_level[level].count) if level in slots_by_level else (),
        }
        for level, title in sorted(titles.items())
    ]


def _flow_pages(cost, capacity):
    return max(1, ceil(cost / capacity))


def page_count(sheet):
    """Estimate the printed pages of one sheet: the character page plus the flowing parts."""
    pages = 1
    if sheet["feature_groups_more"]:
        cost = sum(1 + sum(_row_cost(r) for r in rows) for _, rows in sheet["feature_groups_more"])
        pages += _flow_pages(cost, MORE_FEATURE_CAPACITY)
    cost = len(sheet["inventory"]) + len(sheet["item_blank_lines"]) + (4 if sheet["coins"] else 0)
    pages += _flow_pages(cost, INVENTORY_CAPACITY)
    if sheet["spell_page"]:
        cost = sum(2 + len(g["rows"]) for g in sheet["spell_groups"]) + bool(sheet["pact"]) * 2
        pages += _flow_pages(cost, SPELL_CAPACITY)
    return pages


def sheet_context(tracker, printed_on, character=None):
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
    slots = [b for b in boxes if b.group == "spell_slots"]
    attacks = list(tracker.attacks)
    budget = PAGE_ONE_ROWS - len(slots) - bool(pact) - _attack_cost(attacks)
    first, more = _feature_pages(groups, budget)
    first, more, note_lines = _pull_back_overflow(first, more)
    level = tracker.header.get("level")
    items = [b for b in boxes if b.group == "items"]
    inventory = _inventory(character, items)
    coins = coin_summary(character).parts if character is not None else ()
    sheet = {
        "tracker": tracker,
        "header": tracker.header,
        "reference": tracker.reference,
        "printed_on": printed_on,
        "max_hp": tracker.max_hp,
        "attacks": attacks,
        "proficiency": format_modifier(build_module.proficiency_bonus(level)) if level else None,
        "hit_dice": [_row(b) for b in boxes if b.group == "hit_dice"],
        "slots": [_row(b) for b in slots],
        "pact": _row(pact) if pact else None,
        "spell_levels": levels,
        "spell_show_source": show_source,
        "spell_groups": _spell_groups(levels, slots),
        "is_caster": bool(tracker.reference.get("casting") or tracker.spells or slots or pact),
        "feature_groups": first,
        "feature_groups_more": more,
        "items": [_row(b) for b in items],
        "inventory": inventory,
        "coins": coins,
        "item_blank_lines": _blank_item_rows(inventory, coins),
        "death": range(3),
        "condition_lines": range(3),
        "note_lines": range(note_lines),
    }
    spell_groups = sheet["spell_groups"]
    sheet["spell_page"] = sheet["is_caster"] and any(g["rows"] for g in spell_groups)
    sheet["pages"] = page_count(sheet)
    return sheet
