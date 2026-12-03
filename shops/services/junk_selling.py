"""Shared junk selling service.

Consolidates the duplicated logic from:
- accounts.views.dashboard_quick_actions._rows_sell / _parse_sell
- shops.views.sell_junk._rows / _parse
"""

from typing import Any


def build_junk_rows(character, shop, posted: dict[str, Any] | None = None) -> list[dict]:
    """Build junk rows with price, line total, quest warning and tick state.

    Args:
        character: The character selling junk.
        shop: The shop buying the junk.
        posted: Optional dict with "ticked" (set of item pk strings) and
            "quantities" (dict mapping item pk to quantity) from form data.

    Returns:
        List of row dicts with keys:
        - item: the Item instance
        - junk: total quantity marked as junk (owned and marked)
        - line_total: int, what the shop pays for the selected quantity
        - pays_zero: bool, True if line_total == 0
        - quests: list of Quest instances needing this item
        - ticked: bool, whether the row is ticked for sale
        - quantity: int, the quantity to sell (from posted or default)
    """
    # Lazy imports to avoid circular dependency
    from player_characters.junk import junk_rows
    from quests.services import needed_by_open_quests
    from shops.selling import sale_total

    rows = junk_rows(character)
    needs = needed_by_open_quests(character) if rows else {}
    out = []
    for r in rows:
        quests = needs.get(r.item.pk, [])
        quantity = r.quantity
        if posted is not None:
            quantity = posted["quantities"].get(r.item.pk, quantity)
        line_total = sale_total(shop, r.item, quantity)
        ticked = not quests
        if posted is not None:
            ticked = str(r.item.pk) in posted["ticked"]
        out.append(
            {
                "item": r.item,
                "junk": r.quantity,
                "line_total": line_total,
                "pays_zero": line_total == 0,
                "quests": quests,
                "ticked": ticked,
                "quantity": quantity,
            }
        )
    return out


def parse_sell_form(data, character, shop) -> tuple[list, str | None, dict]:
    """Parse form data into (lines, error, posted).

    Args:
        data: Request.POST or Request.GET (dict-like with getlist/get).
        character: The character selling junk.
        shop: The shop buying the junk.

    Returns:
        Tuple of (lines, error, posted):
        - lines: list of (item, quantity) for sell_many, empty on error
        - error: error message string or None
        - posted: dict with "ticked" (set of item pk strings) and
          "quantities" (dict mapping item pk to int) for re-rendering
    """
    # Lazy imports to avoid circular dependency
    from items.services import StackedPricingService
    from player_characters.junk import junk_rows
    from shops.selling import sale_total

    junk = {r.item.pk: r for r in junk_rows(character)}
    ticked = data.getlist("item")
    quantities = {}
    for pk in junk:
        raw = data.get(f"qty_{pk}", "")
        if raw.strip().lstrip("-").isdigit():
            quantities[pk] = int(raw)
    posted = {"ticked": set(ticked), "quantities": quantities}
    lines = []
    error = None
    for raw_id in ticked:
        if not raw_id.isdigit() or int(raw_id) not in junk:
            return [], "One of the ticked items is not in your junk.", posted
        pk = int(raw_id)
        row = junk[pk]
        quantity = quantities.get(pk)
        if quantity is None or not 1 <= quantity <= row.quantity:
            return [], f"{row.item}: choose a quantity from 1 to {row.quantity}.", posted
        if row.item.is_stacked and sale_total(shop, row.item, quantity) == 0:
            unit_text = StackedPricingService.unit_label(row.item, quantity)
            message = f"{unit_text} is worth less than 1 cp here. Set it aside instead."
            return [], message, posted
        lines.append((row.item, quantity))
    if not lines:
        error = "Tick at least one item."
    return lines, error, posted


def execute_sell_junk(character, shop, lines: list, actor) -> list:
    """Execute the junk sale via sell_many.

    Args:
        character: The character selling junk.
        shop: The shop buying the junk.
        lines: List of (item, quantity) tuples from parse_sell_form.
        actor: The user performing the action (for ledger audit).

    Returns:
        List of LedgerEntry instances created by sell_many.
    """
    # Lazy import to avoid circular dependency
    from shops.selling import sell_many

    return sell_many(character, shop, lines, actor=actor)
