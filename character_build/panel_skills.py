"""Context for the skills and saves panel on the character sheet."""

from player_characters.models import ABILITIES
from player_characters.sheet import DASH

from . import build, numbers
from .choices import can_make_pick

ABILITY_ABBR = {key: (short, label) for key, short, label in ABILITIES}


PASSIVE_SKILLS = (("insight", "Insight"), ("investigation", "Investigation"))


def _passive_rows(character, state):
    """Return Perception, Insight and Investigation passives. A blank total gives a dash."""
    worked = numbers.sheet_numbers(character, build=state)
    perception = worked[("passive_perception", "")].total
    rows = [("Perception", DASH if perception is None else str(perception))]
    for key, label in PASSIVE_SKILLS:
        total = worked[("skill", key)].total
        rows.append((label, DASH if total is None else str(10 + total)))
    return [{"label": label, "value": value} for label, value in rows]


def _skill_groups(skills):
    """Group skill rows by ability in ABILITIES order. Abilities with no skills are left out."""
    groups = []
    for key, abbr, label in ABILITIES:
        rows = [r for r in skills if r["row"].ability == key]
        if rows:
            groups.append({"key": key, "abbr": abbr, "label": label, "rows": rows})
    return groups


def context(request, character):
    """Return the template context for _panel_skills.html."""
    state = build.load_build(character)
    user = getattr(request, "user", None)
    bonus = build.proficiency_bonus(state.total)
    skill_rows = build.skill_rows(character, build=state)
    ability_order = {key: i for i, (key, _abbr, _label) in enumerate(ABILITIES)}
    alpha = {r.key: i for i, r in enumerate(sorted(skill_rows, key=lambda r: r.label.lower()))}
    skills = [
        {"row": r, "alpha": alpha[r.key], "ability_index": ability_order[r.ability]}
        for r in skill_rows
    ]
    return {
        "character": character,
        "club": character.club,
        "bonus": bonus,
        "bonus_text": f"+{bonus}",
        "level_blank": not character.level,
        "save_rows": build.save_rows(character, build=state),
        "skill_rows": skill_rows,
        "skills": skills,
        "trained_rows": [s for s in skills if s["row"].proficient],
        "more_rows": [s for s in skills if not s["row"].proficient],
        "skill_groups": _skill_groups(skills),
        "passive_rows": _passive_rows(character, state),
        "tool_rows": build.tool_rows(character, build=state),
        "resistance_rows": build.resistance_rows(character, build=state),
        "ability_abbr": ABILITY_ABBR,
        "can_edit_marks": bool(user is not None and can_make_pick(user, character)),
    }
