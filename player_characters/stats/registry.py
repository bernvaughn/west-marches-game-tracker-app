"""Card registry for stats page (U174).

Discovers card modules in ``player_characters.stats.cards`` via pkgutil.
Each card module must export a ``CARD`` instance.
"""

import pkgutil
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from accounts.models import Club
from player_characters.stats.threshold import waiting_text
from player_characters.stats.viewer import Viewer


@dataclass(frozen=True, slots=True)
class Card:
    """A stats card plugin.

    Attributes:
        key: Unique identifier (e.g. "richest_coins"). Used for deduplication.
        title: Display title shown in the card header.
        blurb: One-line description shown as subtitle.
        audience: "all" (everyone) or "staff" (GM/admin/superuser only).
        position: Sort order; lower values appear first.
        build: Function ``(club, viewer) -> dict | None``. Returns template
            context for the card, or ``None`` to hide the card entirely.
        template: Template path (e.g. "player_characters/stats/cards/richest_coins.html").
        feature: Optional feature key from accounts.features.FEATURES.
            When set, the card is hidden when the feature is off for the club.
    """

    key: str
    title: str
    blurb: str
    audience: str  # "all" or "staff"
    position: int
    build: Callable[[Club, Viewer], dict[str, Any] | None]
    template: str
    feature: str | None = None


def discover(include_private: bool = False) -> list[Card]:
    """Discover all card modules in ``player_characters.stats.cards``.

    Args:
        include_private: If True, include modules whose name starts with "_"
            (e.g. ``_example``). Default False hides them from the live page.

    Returns:
        List of ``Card`` instances sorted by ``(position, key)``.

    Raises:
        ValueError: If two cards share the same key.
    """
    import player_characters.stats.cards as cards_pkg

    cards: list[Card] = []
    seen_keys: set[str] = set()

    for module_info in pkgutil.iter_modules(cards_pkg.__path__, cards_pkg.__name__ + "."):
        mod_name = module_info.name.split(".")[-1]
        if not include_private and mod_name.startswith("_"):
            continue
        module = __import__(module_info.name, fromlist=["CARD"])
        card = getattr(module, "CARD", None)
        if card is None:
            continue
        if card.key in seen_keys:
            raise ValueError(f"Duplicate card key: {card.key}")
        seen_keys.add(card.key)
        cards.append(card)

    cards.sort(key=lambda c: (c.position, c.key))
    return cards


def cards_for(
    club: Club,
    viewer: Viewer,
    cards: list[Card] | None = None,
) -> list[dict[str, Any]]:
    """Build the card data list for a club and viewer.

    Args:
        club: The club to build cards for.
        viewer: The viewer context (determines staff visibility and amounts).
        cards: Optional pre-discovered card list (used by tests). If None,
            calls ``discover()``.

    Returns:
        List of ``{"card": Card, "data": dict}`` for cards that are visible
        and have non-None data. Staff-only cards are dropped for non-staff
        viewers BEFORE calling ``build``. Cards whose feature is off for the
        club are also skipped. A board without enough data (see ``threshold``) keeps
        its rows and gets a ``waiting`` line that the template shows instead.

    Raises:
        ValueError: If duplicate keys are found in the provided card list.
    """
    if cards is None:
        cards = discover()

    # Check for duplicate keys in the provided list
    seen: set[str] = set()
    for card in cards:
        if card.key in seen:
            raise ValueError(f"Duplicate card key: {card.key}")
        seen.add(card.key)

    from accounts.features import feature_enabled

    result: list[dict[str, Any]] = []
    for card in cards:
        # Drop staff cards for non-staff viewers BEFORE calling build
        if card.audience == "staff" and not viewer.is_staff:
            continue
        # Drop cards whose feature is off for the club
        if card.feature is not None:
            enabled = feature_enabled(club, card.feature)
            if not enabled:
                continue
        data = card.build(club, viewer)
        if data is not None:
            waiting = waiting_text(card.key, data)
            if waiting:
                data = {**data, "waiting": waiting}
            result.append({"card": card, "data": data})
    return result
