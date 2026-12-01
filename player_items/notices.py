"""Helpers for player-item and request decision notices."""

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


def _join_names(names):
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
    note: optional GM note appended as " GM note: <note>"
    """
    if names:
        name_str = _join_names(names)
        text = f"Your request for {subject} for {name_str} was {outcome}."
    else:
        text = f"Your request for {subject} was {outcome}."
    if note:
        text += f" GM note: {note}"
    return text
