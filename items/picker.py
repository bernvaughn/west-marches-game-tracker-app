"""Club-scoped item search for the shared picker component."""

from django.db.models import Exists, F, OuterRef, Q, Value
from django.db.models.functions import Replace

from .models import Item, ItemTag, RecentItemPick, normalize_tag_name

DEFAULT_LIMIT = 30
RECENT_PICKS_LIMIT = 10

# U+FE0F (emoji variation selector-16) turns the preceding glyph into an emoji.
# A search may be typed with or without it, so compare symbols without it.
_EMOJI_VARIATION_SELECTOR = "\ufe0f"


def _query_filter(query, deep=False, include_gm_details=False):
    """
    Build the Q filter for a search query.

    All modes: the whole query matches item name (substring) or magic type
    (exact); each word of 2+ chars matches tag names (retired tags too). The whole query also
    matches the symbol (variation selector stripped on both sides).
    With deep=True (the catalogue): each word of 2+ chars also matches
    description and details.
    With include_gm_details=True (deep only, GMs and club admins): each word
    also matches gm_details.
    """
    words = query.split()

    # Build Q objects for name, magic_type, tag names, and symbol
    q_objects = Q(name__icontains=query) | Q(magic_type__iexact=query)

    # Match the whole query against the symbol (never split it into words).
    # Strip U+FE0F from both query and stored symbol. Skip if query is empty
    # after stripping (e.g., query was only the variation selector).
    symbol_query = query.replace(_EMOJI_VARIATION_SELECTOR, "")
    if symbol_query:
        q_objects |= Q(_symbol_stripped__icontains=symbol_query)

    for word in words:
        if len(word) >= 2:  # Only match tag words of length >= 2
            q_objects |= Q(
                Exists(
                    ItemTag.objects.annotate(
                        _spaced=Replace("name", Value("_"), Value(" "))
                    ).filter(
                        items=OuterRef("pk"), _spaced__icontains=normalize_tag_name(word) or word
                    )
                )
            )
            if deep:
                q_objects |= Q(description__icontains=word) | Q(details__icontains=word)
                if include_gm_details:
                    q_objects |= Q(gm_details__icontains=word)
    return q_objects


def search_items(
    club,
    membership,
    query: str = "",
    *,
    include_retired: bool = False,
    limit: int | None = DEFAULT_LIMIT,
    deep: bool = False,
    include_gm_details: bool = False,
    rarity: str | None = None,
    allowed_as_starting: bool = False,
):
    """
    Search items in a club, scoped to the membership's recent picks.

    Args:
        club: The club to search in.
        membership: The membership doing the search (for recent picks ordering).
        query: Search query string. Matches item name, magic type, or tag names.
        include_retired: Whether to include retired items.
        limit: Maximum number of results to return. None returns every match.
        deep: Also match the symbol, description and details.
        include_gm_details: Also match gm_details (deep only; callers must
            confirm the user may see GM-only details first).
        rarity: Filter by item rarity (e.g., "common", "uncommon").
        allowed_as_starting: When True, only include items with
            no_starting_equipment=False.

    Returns:
        QuerySet of Items ordered by recent picks first, then by name.
    """
    items = Item.objects.for_club(club)

    if not include_retired:
        items = items.filter(retired=False)

    if rarity:
        items = items.filter(rarity=rarity)

    if allowed_as_starting:
        items = items.filter(no_starting_equipment=False)

    if query:
        query = query.strip()
        # Always annotate symbol stripped for symbol matching in all modes.
        items = items.annotate(
            _symbol_stripped=Replace(F("symbol"), Value(_EMOJI_VARIATION_SELECTOR), Value("")),
        )
        items = items.filter(_query_filter(query, deep=deep, include_gm_details=include_gm_details))

    # Annotate with recent pick timestamp for this membership
    recent_subquery = RecentItemPick.objects.filter(
        membership=membership,
        item=OuterRef("pk"),
    ).order_by("-used_at")

    items = items.annotate(
        recent_pick_used_at=Exists(recent_subquery.values("used_at")[:1]),
    ).order_by("-recent_pick_used_at", "name")

    items = items.prefetch_related("tags")

    if limit is None:
        return items
    return items[:limit]


def record_pick(membership, item):
    """
    Record that a membership picked an item.

    Keeps only the last RECENT_PICKS_LIMIT picks per membership.
    """
    from django.utils import timezone

    # Use update_or_create to update the timestamp if the pick already exists
    RecentItemPick.objects.update_or_create(
        membership=membership,
        item=item,
        defaults={"used_at": timezone.now()},
    )

    # Trim to last RECENT_PICKS_LIMIT picks
    excess_pks = list(
        RecentItemPick.objects.filter(membership=membership)
        .order_by("-used_at")
        .values_list("pk", flat=True)[RECENT_PICKS_LIMIT:]
    )
    if excess_pks:
        RecentItemPick.objects.filter(pk__in=excess_pks).delete()
