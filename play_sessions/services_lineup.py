"""Build the "Likely party" preview for the session page (U524)."""

from player_characters.classes import class_rows, class_summary_with_subclass

from . import core
from .models import AttendanceHint, PlayerRSVP
from .services_attendance import who_is_coming

FRONT_LINE = "Front line"
SUPPORT = "Support"
STRIKER = "Striker"
CASTER = "Caster"
FLEXIBLE = "Flexible"

ROLE_BY_CLASS = {
    "barbarian": FRONT_LINE,
    "fighter": FRONT_LINE,
    "paladin": FRONT_LINE,
    "bard": SUPPORT,
    "cleric": SUPPORT,
    "druid": SUPPORT,
    "monk": STRIKER,
    "ranger": STRIKER,
    "rogue": STRIKER,
    "sorcerer": CASTER,
    "warlock": CASTER,
    "wizard": CASTER,
}
ROLE_ORDER = [FRONT_LINE, SUPPORT, STRIKER, CASTER, FLEXIBLE]


def first_class_name(character):
    """Return the name of the first class, or an empty string."""
    rows = class_rows(character)
    if not rows:
        return ""
    name = (rows[0].name or "").strip()
    if not name and character.class_option is not None:
        name = character.class_option.name.strip()
    return name


def role_for(character):
    """Return the role of a character from its first class."""
    return ROLE_BY_CLASS.get(first_class_name(character).casefold(), FLEXIBLE)


def level_range_label(levels):
    """Return "Level 3", "Levels 3–5" or "Level ?" for a list of levels."""
    known = [level for level in levels if level is not None]
    if not known:
        return "Level ?"
    low, high = min(known), max(known)
    if low == high:
        return f"Level {low}"
    return f"Levels {low}–{high}"


def _role_mix(roles):
    parts = []
    for role in ROLE_ORDER:
        count = roles.count(role)
        if count:
            parts.append(f"{count} {role.lower()}")
    return ", ".join(parts)


def party_lineup(session):
    """Return the header, one card per "yes" member and the "maybe" count."""
    data = who_is_coming(session)
    hinted = set(
        AttendanceHint.objects.filter(session=session).values_list("character_id", flat=True)
    )
    cards = []
    maybe_count = 0
    for _label, rows in data["groups"]:
        for row in rows:
            if row["answer"] == PlayerRSVP.Answer.MAYBE:
                maybe_count += 1
                continue
            if row["answer"] != PlayerRSVP.Answer.YES:
                continue
            shown = [c for c in row["characters"] if core.character_is_active(c)]
            chosen = [c for c in shown if c.pk in hinted]
            shown = chosen or shown
            if not shown:
                continue
            cards.append(
                {
                    "player_name": row["player_name"],
                    "member": row["member"],
                    "level_range": level_range_label([c.level for c in shown]),
                    "characters": [
                        {
                            "character": c,
                            "class_summary": class_summary_with_subclass(c),
                            "role": role_for(c),
                            "level_label": level_range_label([c.level]),
                        }
                        for c in shown
                    ],
                }
            )
    everyone = [entry for card in cards for entry in card["characters"]]
    header = ""
    if everyone:
        header = " · ".join(
            [
                level_range_label([e["character"].level for e in everyone]),
                _role_mix([e["role"] for e in everyone]),
            ]
        )
    return {"cards": cards, "header": header, "maybe_count": maybe_count}
