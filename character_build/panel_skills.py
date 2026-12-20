"""Context for the skills and saves panel on the character sheet."""

from player_characters.models import ABILITIES

from . import build
from .choices import can_make_pick

ABILITY_ABBR = {key: (short, label) for key, short, label in ABILITIES}


def context(request, character):
    """Return the template context for _panel_skills.html."""
    state = build.load_build(character)
    user = getattr(request, "user", None)
    bonus = build.proficiency_bonus(state.total)
    return {
        "character": character,
        "club": character.club,
        "bonus": bonus,
        "bonus_text": f"+{bonus}",
        "level_blank": not character.level,
        "save_rows": build.save_rows(character, build=state),
        "skill_rows": build.skill_rows(character, build=state),
        "tool_rows": build.tool_rows(character, build=state),
        "resistance_rows": build.resistance_rows(character, build=state),
        "ability_abbr": ABILITY_ABBR,
        "can_edit_marks": bool(user is not None and can_make_pick(user, character)),
    }
