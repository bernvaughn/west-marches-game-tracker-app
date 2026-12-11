"""Character selector context (Contract): provides quick stats
for each character in the selector dropdown."""

from django.db.models import Sum

from downtime.models import DowntimePointEntry

from .inventory import coin_summary
from .junk import junk_rows, junk_value


def character_selector_context(character, request=None):
    """Return a dict of quick stats for a character to show in the selector.

    When ``request`` is provided, includes ``todo`` -- the count of not-done
    rows on the character's Ready card. When ``request`` is None (e.g., the
    sole-character ``character_summary`` filter), ``todo`` is 0.
    """
    # Coins
    coins = coin_summary(character)
    coin_str = ""
    if coins.owned > 0:
        parts = []
        for denom, amount in coins.parts:
            if amount > 0:
                parts.append(f"{amount} {denom}")
        coin_str = " ".join(parts)

    # Junk count
    junk = junk_rows(character)
    junk_total_qty = sum(r.quantity for r in junk)
    junk_val = junk_value(character, junk)

    # Downtime points
    dt_balance = (
        DowntimePointEntry.objects.filter(character=character).aggregate(total=Sum("delta"))[
            "total"
        ]
        or 0
    )

    # To-do count from Ready card (only when request is available)
    todo = 0
    if request is not None:
        from accounts.dashboard_ready import todo_count

        # Lazy import to avoid cycle: dashboard_ready imports player_characters
        club = getattr(request, "club", None)
        membership = getattr(request, "membership", None)
        if club is not None and membership is not None:
            todo = todo_count(request, club, character, membership)

    return {
        "coins": coin_str,
        "junk_qty": junk_total_qty,
        "junk_value": junk_val,
        "downtime": dt_balance,
        "todo": todo,
    }


def all_characters_selector_context(request):
    """Return a list of (character, context) for all owned characters, dead last.

    Results are memoised on the request so the top bar and dashboard header
    (both of which call the ``all_selector_context`` tag) share one pass.
    """
    cache = getattr(request, "_wm_selector_ctx_cache", None)
    if cache is not None:
        return cache

    from .selection import own_characters

    characters = list(own_characters(request))
    characters.sort(key=lambda c: (c.is_dead, c.name.lower()))
    result = [(c, character_selector_context(c, request)) for c in characters]

    request._wm_selector_ctx_cache = result
    return result
