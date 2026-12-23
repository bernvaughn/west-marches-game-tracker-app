"""Context for the Numbers section of the character sheet.

``working`` turns one ``SheetNumber`` into a display dict for ``_number_working.html``.
Later epics reuse both for their own numbers.
"""

from django.urls import reverse

from character_options import movement, rules
from player_characters.sheet import DASH, format_modifier

from . import numbers
from .adjustments import can_adjust

COMBAT = ["ac", "max_hp", "passive_perception", "initiative"]
COMBAT_EXPLAIN = {
    "ac": "ac",
    "max_hp": "hp",
    "passive_perception": "passive_perception",
    "initiative": "initiative",
}


def adjust_url(club_slug, pk, number):
    """Return the URL of the Adjust modal of one number."""
    if number.key:
        return reverse(
            "character_build:number_adjust_key", args=[club_slug, pk, number.target, number.key]
        )
    return reverse("character_build:number_adjust", args=[club_slug, pk, number.target])


def _line(line):
    return {
        "label": line.label,
        "amount_text": format_modifier(line.amount) if line.counted and not line.advantage else "",
        "detail": line.detail,
        "counted": line.counted,
    }


def working(number, url=""):
    """Return the display dict of a number: total, base, effect lines and adjustment."""
    base = number.base
    return {
        "label": number.label,
        "total_text": DASH if number.total is None else str(number.total),
        "base": {
            "label": base.label,
            "value_text": DASH if base.amount is None else str(base.amount),
            "detail": base.detail,
        },
        "lines": [_line(line) for line in number.effects],
        "adjustment": _line(number.adjustment) if number.adjustment is not None else None,
        "advantage": number.advantage,
        "adjust_url": url,
    }


def speed_working(character):
    """Return the display dict of the Speed row, read from the species."""
    species = character.species_option
    speed = species.speed if species is not None else None
    if species is None:
        label, detail = "Species", "Choose a species to see a speed."
    elif speed is None:
        label, detail = f"Species: {species.name}", "The club has not set a speed for this species."
    else:
        label, detail = f"Species: {species.name}", "Features that change speed are not counted."
    text = DASH if speed is None else f"{speed} ft"
    return _species_row("Speed", text, label, detail)


def _species_row(label, text, source, detail):
    return {
        "label": label,
        "total_text": text,
        "base": {"label": source, "value_text": text, "detail": detail},
        "lines": [],
        "adjustment": None,
        "advantage": None,
        "adjust_url": "",
    }


def _species_movement(character):
    species = character.species_option
    source = f"Species: {species.name}" if species else "Species"
    if species:
        for speed in movement.speed_rows(species):
            feet = speed["feet"]
            text = DASH if feet is None else f"{feet} ft"
            detail = ""
            if speed["equals_walk"]:
                detail = (
                    "Equal to walking speed, which the club has not set."
                    if feet is None
                    else "Equal to walking speed."
                )
            yield _species_row(speed["label"], text, source, detail)

    size = movement.character_size(character)
    detail = ""
    if size["picked"]:
        detail = f"Your pick: {movement.size_text(species.sizes)}."
    elif size["needs_pick"]:
        detail = "Pick a size on the character edit page."
    elif species is None:
        detail = "Choose a species to see a size."
    elif not size["text"]:
        detail = "The club has not set a size for this species."
    yield _species_row("Size", size["text"] or DASH, source, detail)


def context(request, character):
    """Return the template context for _panel_numbers.html."""
    all_numbers = numbers.sheet_numbers(character)
    user = getattr(request, "user", None)
    allowed = bool(user is not None and can_adjust(user, character))
    club_slug = character.club.slug

    def build(keys):
        out = []
        for key in keys:
            number = all_numbers.get(key)
            if number is not None:
                row = working(
                    number, adjust_url(club_slug, character.pk, number) if allowed else ""
                )
                if key[0] in COMBAT_EXPLAIN and not key[1]:
                    row["explain"] = COMBAT_EXPLAIN[key[0]]
                out.append(row)
        return out

    abilities = [("ability", key) for key, _short, _label in rules.ABILITIES]
    combat = [(target, "") for target in COMBAT]
    skills = [("save", key) for key, _label in rules.SAVES]
    skills += [("skill", key) for key, _label, _ability in rules.SKILLS]
    unset = any(getattr(character, key) is None for key, _short, _label in rules.ABILITIES)
    link = {
        "label": "Set ability scores" if unset else "Ability scores",
        "url": reverse("character_build:abilities", args=[club_slug, character.pk]),
    }
    return {
        "character": character,
        "groups": [
            {
                "title": "Ability scores",
                "numbers": build(abilities),
                "link": link,
                "explain": "ability_score",
            },
            {
                "title": "Combat",
                "numbers": [
                    *build(combat),
                    {**speed_working(character), "explain": "speed"},
                    *_species_movement(character),
                ],
            },
        ],
        "skills": {"title": "Skills and saves", "numbers": build(skills)},
    }
