"""Shared junk selling logic used by dashboard quick actions and shop sell views."""

from items.services import StackedPricingService


def _get_junk_summary():
    from player_characters.junk import get_junk_summary

    return get_junk_summary


def _get_needed_by_open_quests():
    from quests.services import needed_by_open_quests

    return needed_by_open_quests


def _get_sale_total():
    from shops.selling import sale_total

    return sale_total


def _get_sell_many():
    from shops.selling import sell_many

    return sell_many


def build_junk_rows(character, shop, posted=None):
    """Junk rows with price, line total, quest warning and tick state.

    Returns list of dicts with keys: item, junk, line_total, pays_zero, quests, ticked, quantity.
    """
    get_junk_summary = _get_junk_summary()
    needed_by_open_quests = _get_needed_by_open_quests()
    sale_total = _get_sale_total()
    summary = get_junk_summary(character)
    rows = summary["rows"]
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


def parse_sell_form(data, character, shop):
    """Return (lines, error, posted) from form data. A bad id or quantity refuses the sale.

    Args:
        data: QueryDict-like object (request.POST or request.GET)
        character: PlayerCharacter instance
        shop: Shop instance

    Returns:
        tuple: (lines, error, posted) where
            lines: list of (item, quantity) tuples for valid ticked items
            error: str error message or None
            posted: dict with 'ticked' (set of item pk strings) and 'quantities' (dict pk->qty)
    """
    get_junk_summary = _get_junk_summary()
    sale_total = _get_sale_total()
    summary = get_junk_summary(character)
    junk = {r.item.pk: r for r in summary["rows"]}
    ticked = data.getlist("item")
    quantities = {}
    for pk in junk:
        raw = data.get(f"qty_{pk}", "")
        if raw.strip().lstrip("-").isdigit():
            quantities[pk] = int(raw)
    posted = {"ticked": set(ticked), "quantities": quantities}
    lines, error = [], None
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
            return ([], message, posted)
        lines.append((row.item, quantity))
    if not lines:
        error = "Tick at least one item."
    return lines, error, posted


def execute_sell_junk(character, shop, lines, actor):
    """Execute the sale via sell_many and return the ledger entries.

    Args:
        character: PlayerCharacter instance
        shop: Shop instance
        lines: list of (item, quantity) tuples
        actor: User instance (request.user)

    Returns:
        list of LedgerEntry instances
    """
    sell_many = _get_sell_many()
    return sell_many(character, shop, lines, actor=actor)
