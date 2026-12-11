"""Find similar item names within a club.

This module provides utilities to detect near-duplicate item names by comparing
normalized word sets. It considers active catalogue items and pending proposals
(item_create, item_update with new_name, and bundle children of kind item_create).

A warning is generated when two names have equal word sets, or one is a subset
of the other (both non-empty). This catches cases like "Hooded lantern" vs
"Lantern, Hooded" (equal sets) and "Rope" vs "Hempen rope (50 ft)" (subset).
"""

import re

from agent_access.models import ProposedChange
from items.models import Item

MAX_SIMILAR = 5

# Bracket types to strip
_BRACKET_RE = re.compile(r"[\(\[\{][^\)\]\}]*[\)\]\}]")
# Non-alphanumeric runs to replace with space
_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")


def _singularize(word: str) -> str:
    """Apply simple plural-to-singular rules.

    Rules (applied in order):
    - ies -> y (cities -> city)
    - ses/xes/zes/ches/shes -> drop es (boxes -> box, watches -> watch)
    - trailing s (not ss) dropped (torches -> torch, but glass -> glass)
    - words of 3 letters or fewer stay as they are
    """
    if len(word) <= 3:
        return word
    if word.endswith("ies"):
        return word[:-3] + "y"
    if word.endswith(("ses", "xes", "zes", "ches", "shes")):
        return word[:-2]
    if word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def normalize_words(name: str) -> frozenset[str]:
    """Normalize a name into a frozenset of words.

    Steps:
    1. Casefold (lowercase, locale-independent)
    2. Remove text in (), [], {}
    3. Replace non-alphanumeric runs with a space
    4. Split on whitespace
    5. Singularize each word
    6. Return as frozenset (word order lost)

    Args:
        name: The item name to normalize.

    Returns:
        A frozenset of normalized words.
    """
    if not name:
        return frozenset()

    # 1. Casefold
    s = name.casefold()

    # 2. Remove text in brackets
    s = _BRACKET_RE.sub("", s)

    # 3. Replace non-alphanumeric with space
    s = _NON_ALNUM_RE.sub(" ", s)

    # 4. Split and 5. singularize
    words = [_singularize(w) for w in s.split() if w]

    return frozenset(words)


def _jaccard(set_a: frozenset[str], set_b: frozenset[str]) -> float:
    """Compute Jaccard similarity coefficient between two sets."""
    if not set_a or not set_b:
        return 0.0
    intersection = len(set_a & set_b)
    union = len(set_a | set_b)
    return intersection / union if union else 0.0


def _is_similar(set_a: frozenset[str], set_b: frozenset[str]) -> bool:
    """Check if two word sets are similar.

    Similar means: equal sets, or one is a subset of the other (both non-empty).
    """
    if not set_a or not set_b:
        return False
    return set_a == set_b or set_a.issubset(set_b) or set_b.issubset(set_a)


def find_similar_item_names(
    club,
    name: str,
    exclude_item_pk: int | None = None,
    exclude_change_ids: list[int] | None = None,
) -> list[dict]:
    """Find active items and pending proposals with similar names.

    Searches within the given club only. Ignores retired items.
    For item_update, exclude the item being renamed (exclude_item_pk).
    For proposals, exclude changes in exclude_change_ids (e.g., the bundle's
    own children, or the change being validated).

    Args:
        club: The Club to search in.
        name: The proposed name to check.
        exclude_item_pk: Item primary key to exclude (for rename).
        exclude_change_ids: List of ProposedChange pks to exclude.

    Returns:
        List of dicts with keys:
        - "name": the matched name
        - "item_id": int (for catalogue items)
        - "proposed_change_id": int (for proposals)
        - "score": float (Jaccard similarity, 1.0 for equal sets)
        Sorted by score desc, then name casefold, then id. At most MAX_SIMILAR.
    """
    if not name:
        return []

    target_set = normalize_words(name)
    if not target_set:
        return []

    exclude_change_ids = set(exclude_change_ids or [])

    candidates = []

    # 1. Active catalogue items (retired=False)
    # Skip exact case-insensitive match - exact-name refusal already handles it
    items_qs = Item.objects.for_club(club).filter(retired=False).values_list("pk", "name")
    if exclude_item_pk is not None:
        items_qs = items_qs.exclude(pk=exclude_item_pk)

    for item_pk, item_name in items_qs:
        if item_name.casefold() == name.casefold():
            continue  # exact match handled by existing refusal
        item_set = normalize_words(item_name)
        if _is_similar(target_set, item_set):
            score = _jaccard(target_set, item_set)
            candidates.append(
                {
                    "name": item_name,
                    "item_id": item_pk,
                    "proposed_change_id": None,
                    "score": score,
                }
            )

    # 2. Pending proposals: item_create, item_update (with new_name), bundle
    # children (item_create with parent)
    proposals_qs = (
        ProposedChange.objects.for_club(club)
        .filter(status=ProposedChange.Status.PENDING, kind__in=["item_create", "item_update"])
        .exclude(pk__in=exclude_change_ids)
        .values_list("pk", "kind", "payload", "parent_id")
    )

    for change_pk, kind, payload, _parent_id in proposals_qs:
        # For item_update, the proposed name is in new_name; for item_create it's in name
        if kind == "item_update":
            prop_name = payload.get("new_name", "")
        else:
            prop_name = payload.get("name", "")

        if not prop_name:
            continue

        if prop_name.casefold() == name.casefold():
            continue  # exact match handled elsewhere

        prop_set = normalize_words(prop_name)
        if _is_similar(target_set, prop_set):
            score = _jaccard(target_set, prop_set)
            candidates.append(
                {
                    "name": prop_name,
                    "item_id": None,
                    "proposed_change_id": change_pk,
                    "score": score,
                }
            )

    # Sort by score desc, then name casefold, then id
    candidates.sort(
        key=lambda c: (-c["score"], c["name"].casefold(), c["item_id"] or c["proposed_change_id"])
    )

    return candidates[:MAX_SIMILAR]


def format_similar_warning(matches: list[dict]) -> str:
    """Format a list of matches into a warning string.

    Example:
      'Similar item names (warning only): "Lantern, Hooded" (item_id=12),
      "Hooded lantern" (proposed_change_id=40).'
    """
    if not matches:
        return ""

    parts = []
    for m in matches:
        if m["item_id"] is not None:
            parts.append(f'"{m["name"]}" (item_id={m["item_id"]})')
        else:
            parts.append(f'"{m["name"]}" (proposed_change_id={m["proposed_change_id"]})')

    return "Similar item names (warning only): " + ", ".join(parts) + "."
