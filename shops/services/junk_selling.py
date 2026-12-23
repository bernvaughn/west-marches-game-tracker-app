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
    from shops.buy_rules import buy_terms
    from shops.selling import sale_total

    rows = junk_rows(character)
    terms = buy_terms(shop, [r.item for r in rows]) if rows else {}
    needs = needed_by_open_quests(character) if rows else {}
    out = []
    for r in rows:
        quests = needs.get(r.item.pk, [])
        quantity = r.quantity
        if posted is not None:
            quantity = posted["quantities"].get(r.item.pk, quantity)
        refused = terms[r.item.pk] is None
        line_total = 0 if refused else sale_total(shop, r.item, quantity)
        ticked = not quests and not refused
        if posted is not None:
            ticked = str(r.item.pk) in posted["ticked"]
        out.append(
            {
                "item": r.item,
                "junk": r.quantity,
                "line_total": line_total,
                "refused": refused,
                "pays_zero": line_total == 0,
                "quests": quests,
                "ticked": ticked,
                "quantity": quantity,
            }
        )
    return out


def split_refused(rows: list[dict]) -> tuple[list[dict], list[dict]]:
    """Split rows from build_junk_rows into (offered, refused) by the shop's buy rules."""
    offered = [r for r in rows if not r["refused"]]
    return offered, [r for r in rows if r["refused"]]


def junk_offers(shops, items):
    """Yield (shop, refused_items) for each shop that buys at least one of items.

    Calls buy_terms once per shop and keeps the order of shops and items.
    """
    from shops.buy_rules import buy_terms

    for shop in shops:
        terms = buy_terms(shop, items)
        if any(terms[item.pk] is not None for item in items):
            yield shop, [item for item in items if terms[item.pk] is None]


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
    from shops.buy_rules import shop_buys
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
        if not shop_buys(shop, row.item):
            return [], f"{shop} does not buy {row.item}.", posted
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


def rows_total(rows: list[dict]) -> int:
    """Sum line_total for ticked rows with valid quantity.

    Args:
        rows: List of row dicts from build_junk_rows.

    Returns:
        Sum of line_total for rows where ticked is True and
        1 <= quantity <= junk.
    """
    total = 0
    for r in rows:
        if r["ticked"] and 1 <= r["quantity"] <= r["junk"]:
            total += r["line_total"]
    return total


def sold_message(shop, entries) -> str:
    """The text that tells the player what a junk sale paid."""
    from ledger.coins import format_coins

    total = sum(line.coins for entry in entries for line in entry.lines.all() if line.coins)
    return f"Sold junk to {shop} for {format_coins(total)}."


def sell_junk_post(
    request, character, shop, data, *, flash=True
) -> tuple[str | None, list | None, list | None]:
    """Process a POST to sell junk.

    Args:
        request: The HttpRequest (for messages and actor).
        character: The character selling junk.
        shop: The shop buying the junk.
        data: Request.POST or QueryDict.
        flash: Queue the "Sold junk" message. Pass False when the caller shows it itself.

    Returns:
        Tuple of (error, posted, entries):
        - error: error message string or None
        - posted: dict with ticked/quantities for re-render, or None on success
        - entries: list of LedgerEntry on success, None on error
    """
    # Lazy imports
    from django.contrib import messages

    from player_characters.life import LifeError
    from shops.services import ShopError

    lines, error, posted = parse_sell_form(data, character, shop)
    if error is None:
        try:
            entries = execute_sell_junk(character, shop, lines, actor=request.user)
        except (ShopError, LifeError) as exc:
            error = str(exc)
            return error, posted, None
        else:
            if flash:
                messages.success(request, sold_message(shop, entries))
            return None, None, entries
    return error, posted, None
