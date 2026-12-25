"""Helpers for player-item and request decision notices."""

from ledger.coins import format_coins
from player_items.models import PlayerNotice


def notify_decision(membership, character, text):
    """Write a PlayerNotice of kind GENERIC for a request decision.

    Returns the created notice.
    """
    return PlayerNotice.objects.create(
        membership=membership,
        club=membership.club,
        character=character,
        kind=PlayerNotice.Kind.GENERIC,
        text=text,
    )


def join_names(names):
    """Join character names with ', ' and ' and '."""
    if not names:
        return ""
    if len(names) == 1:
        return names[0]
    if len(names) == 2:
        return f"{names[0]} and {names[1]}"
    return f"{', '.join(names[:-1])} and {names[-1]}"


def decision_text(subject, names, outcome, note=""):
    """Build decision notice text.

    subject: e.g. "1 downtime point" or "2 downtime points"
    names: list of character names
    outcome: "approved" or "declined"
    note: optional game master note appended as " Game master note: <note>"
    """
    if names:
        name_str = join_names(names)
        text = f"Your request for {subject} for {name_str} was {outcome}."
    else:
        text = f"Your request for {subject} was {outcome}."
    if note:
        text += f" Game master note: {note}"
    return text


def _gain_parts(lines):
    parts = []
    for line in lines:
        if line.coins and line.coins > 0:
            parts.append(format_coins(line.coins))
        elif line.item and line.quantity and line.quantity > 0:
            if line.quantity == 1:
                parts.append(line.item.name)
            else:
                parts.append(f"{line.quantity} x {line.item.name}")
    return parts


def transfer_text(actor, source, target, lines, note=""):
    """Build notice text for coins and items moved between characters."""
    parts = _gain_parts(lines)
    if not parts:
        return ""
    text = f"{actor} moved {', '.join(parts)} from {source.name} to {target.name}"
    if note:
        text += f" ({note.rstrip('.')})"
    return text + "."


def award_text(actor, character, lines, note=""):
    """Build notice text for a loot/coins award.

    Only includes gain lines (coins > 0, quantity > 0). Quantity 1 shows
    the bare item name. A note with a trailing period loses it.
    Returns empty string when no gain line.
    """
    gain_lines = _gain_parts(lines)
    if not gain_lines:
        return ""
    actor_name = str(actor)
    char_name = character.name
    text = f"{actor_name} awarded {char_name} {', '.join(gain_lines)}"
    if note:
        # Strip trailing period from note to avoid double period
        note = note.rstrip(".")
        text += f" ({note})"
    text += "."
    return text


def points_text(actor, character, delta, note=""):
    """Build notice text for a downtime points award.

    Singular for 1 point. A note with a trailing period loses it.
    """
    actor_name = str(actor)
    char_name = character.name
    point_word = "point" if abs(delta) == 1 else "points"
    text = f"{actor_name} awarded {char_name} {abs(delta)} downtime {point_word}"
    if note:
        note = note.rstrip(".")
        text += f" ({note})"
    text += "."
    return text


def notify_award(actor, character, text):
    """Create a GENERIC notice for an award, unless skipped.

    Skips when text is empty, character has no owner, or the owner
    is the actor making the award. Callers should pass characters
    with select_related("owner") to avoid a query per row.
    """
    if not text:
        return None
    owner = character.owner
    if owner is None:
        return None
    if owner.user_id == actor.pk:
        return None
    return notify_decision(owner, character, text)


def sheet_notices_context(request, character):
    """Context for the sheet notices strip: the owner's open notices.

    ``can_dismiss_all`` is true for the owner when two or more listed notices
    belong to this character.
    """
    notices = list(
        PlayerNotice.objects.for_club(request.club)
        .filter(membership=character.owner, dismissed_at__isnull=True)
        .select_related("character")
    )
    own = sum(1 for n in notices if n.character_id == character.pk)
    is_owner = getattr(request, "membership", None) == character.owner
    return {"notices": notices, "character": character, "can_dismiss_all": is_owner and own >= 2}
