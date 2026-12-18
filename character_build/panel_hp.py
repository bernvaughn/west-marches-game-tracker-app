"""The hit points section of the character sheet. It adds no query of its own."""

from django.urls import reverse

from accounts.permissions import membership_in

from . import hit_points, numbers, panel_numbers

METHOD_LABELS = {
    hit_points.FIRST: "Full die",
    "hand": numbers.IN_HAND_NUMBER,
    "fixed": "Fixed value",
    "rolled": "Rolled",
    "set": "Set by a person",
}


def method_label(lv):
    """Return the words for how a level got its value."""
    if lv.method is None:
        return "Pending" if lv.die is not None else "No hit die"
    return METHOD_LABELS.get(lv.method, lv.method)


def context(request, character):
    """Return the context of _panel_hp.html, or None for a character with no class levels."""
    levels = hit_points.levels(character)
    if not levels:
        return None
    pending = [lv for lv in levels if lv.pending]
    user = getattr(request, "user", None)
    membership = membership_in(user, character.club_id) if user is not None else None
    slug = character.club.slug
    page_url = reverse("character_build:hit_points", args=[slug, character.pk])
    hand_levels = [lv for lv in levels if lv.method == "hand"]
    shown = [lv for lv in levels if lv.method != "hand"]
    number = numbers.sheet_number(character, "max_hp")
    return {
        "character": character,
        "working": panel_numbers.working(number),
        "rows": [{"lv": lv, "label": method_label(lv)} for lv in shown],
        "hand_count": len(hand_levels),
        "pending_count": len(pending),
        "choose_url": page_url if pending and hit_points.can_choose(membership, character) else "",
        "page_url": page_url,
        "missing_die": sorted({lv.class_name for lv in levels if lv.die is None}),
    }
