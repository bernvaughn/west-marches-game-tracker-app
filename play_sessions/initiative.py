"""Send chosen characters to Improved Initiative (https://improvedinitiative.app/).

The game master picks a table on our server. We keep the pick in the login session
and build the ``Combatants`` JSON that Improved Initiative's launch form takes.
Our server sends nothing to Improved Initiative; the browser posts the form.
"""

import json

from player_characters import sheet

from .models import PlayerRSVP
from .services_attendance import active_characters

SESSION_KEY = "initiative_picks"
KEEP_SESSIONS = 20

ROW_YES = "yes"
ROW_MAYBE = "maybe"
ROW_OTHER = "other"


def initiative_modifier(character):
    """The initiative modifier to send, or None when the character has no number.

    This is the ONE place that decides it. Today it is the Dexterity modifier.
    The open epic "Passive Perception and initiative worked out on the sheet" will
    swap this body for ``character_build.numbers.sheet_number(character,
    "initiative").total``, so the sheet and this export agree. Change nothing else.
    """
    return sheet.ability_modifier(character.dexterity)


def combatant(club, character):
    """One Improved Initiative combatant. Blank numbers are left out. No player data."""
    data = {
        "Id": f"{club.slug}-character-{character.pk}",
        "Name": character.name,
    }
    if character.armor_class is not None:
        data["AC"] = {"Value": character.armor_class}
    if character.max_hp is not None:
        data["HP"] = {"Value": character.max_hp, "Max": character.max_hp}
    modifier = initiative_modifier(character)
    if modifier is not None:
        data["InitiativeModifier"] = modifier
    data["Player"] = "player"
    return data


def combatants_json(club, characters):
    return json.dumps(
        [combatant(club, c) for c in characters], separators=(",", ":"), ensure_ascii=False
    )


def _row(character, group):
    modifier = initiative_modifier(character)
    return {
        "character": character,
        "group": group,
        "level": character.level if character.level is not None else sheet.DASH,
        "ac": character.armor_class if character.armor_class is not None else sheet.DASH,
        "max_hp": character.max_hp if character.max_hp is not None else sheet.DASH,
        "initiative": sheet.format_modifier(modifier),
        "ac_missing": character.armor_class is None,
        "hp_missing": character.max_hp is None,
        "initiative_missing": modifier is None,
    }


def picker_rows(club, session):
    """Active characters as rows: Yes first, then Maybe, then everyone else."""
    answers = dict(PlayerRSVP.objects.filter(session=session).values_list("member_id", "answer"))
    rows = []
    for character in active_characters(club, session):
        answer = answers.get(character.owner_id)
        if answer == PlayerRSVP.Answer.YES:
            group = ROW_YES
        elif answer == PlayerRSVP.Answer.MAYBE:
            group = ROW_MAYBE
        else:
            group = ROW_OTHER
        rows.append(_row(character, group))
    order = {ROW_YES: 0, ROW_MAYBE: 1, ROW_OTHER: 2}
    rows.sort(key=lambda r: order[r["group"]])
    return rows


def saved_pick(request, session):
    """Character ids this login last picked for this session."""
    picks = request.session.get(SESSION_KEY, {})
    return [int(i) for i in picks.get(str(session.pk), [])]


def save_pick(request, session, ids):
    picks = request.session.get(SESSION_KEY, {})
    picks.pop(str(session.pk), None)  # re-insert so it counts as the most recent
    picks[str(session.pk)] = [int(i) for i in ids]
    while len(picks) > KEEP_SESSIONS:
        picks.pop(next(iter(picks)))
    request.session[SESSION_KEY] = picks
