"""What a character looks like and, for game masters, how they act.

One helper feeds the roster "About" fold and the wrap-up "About the characters who played"
fold, so the rule for who sees personality notes lives in one place.
"""

from accounts.permissions import can_see_gm_details

from .templatetags.character_tags import appearance_line


def about_fields(character, show_private):
    """``(label, text)`` pairs. Personality notes come last and only when ``show_private``."""
    fields = []
    measurements = appearance_line(character)
    if measurements:
        fields.append(("Height and weight", measurements))
    description = character.physical_description.strip()
    if description:
        fields.append(("Physical description", description))
    if show_private:
        fields.extend((label, text) for _, label, text in character.personality_entries())
    return fields


def about_section(user, club, characters, played_ids):
    """The data for the wrap-up fold, or ``None`` when no character has anything to show."""
    show_private = can_see_gm_details(user, club)
    entries = []
    for character in characters:
        public = about_fields(character, False)
        private = about_fields(character, show_private)[len(public) :]
        base = f"about-{character.pk}"
        entries.append(
            {
                "character": character,
                "public": [(label, text, f"{base}-p{n}") for n, (label, text) in enumerate(public)],
                "private": [
                    (label, text, f"{base}-q{n}") for n, (label, text) in enumerate(private)
                ],
                "filled": bool(public or private),
                "hidden": character.pk not in played_ids,
            }
        )
    if not any(e["filled"] for e in entries):
        return None
    return {
        "show_private": show_private,
        "entries": entries,
        "shown": any(e["filled"] and not e["hidden"] for e in entries),
    }
