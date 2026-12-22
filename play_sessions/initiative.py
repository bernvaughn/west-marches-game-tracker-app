"""Send chosen characters to Improved Initiative (https://improvedinitiative.app/).

The game master picks a table on our server. We keep the pick in the login session
and build the ``Combatants`` JSON that Improved Initiative's launch form takes.
Our server sends nothing to Improved Initiative; the browser posts the form.
"""

import json

from character_ac import worn
from character_build import build, numbers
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

    This is the ONE place that decides it. It is the worked initiative from the sheet,
    adjustment line included.
    """
    return numbers.sheet_number(character, "initiative").total


def initiative_advantage(character):
    """True when a counted effect gives advantage on initiative rolls."""
    return bool(numbers.sheet_number(character, "initiative").advantage)


def worked_ac_ids(characters):
    """Return the ids of the characters whose AC is worked out, in one query."""
    from character_ac.models import CharacterAc

    return set(
        CharacterAc.objects.filter(
            character__in=[c.pk for c in characters], method=CharacterAc.Method.WORKED
        ).values_list("character_id", flat=True)
    )


def _armor_class(character, worked):
    """The AC to show: the sheet's worked AC, or the stored number when set by hand."""
    if character.pk in worked or character.armor_class is None:
        return sheet.combat_numbers(character)["ac"]
    return character.armor_class


def max_hp(character):
    """The worked max HP, or None when it cannot be worked out."""
    return numbers.sheet_number(character, "max_hp").total


def combatant(club, character, worked=None):
    """One Improved Initiative combatant. Blank numbers are left out. No player data."""
    data = {
        "Id": f"{club.slug}-character-{character.pk}",
        "Name": character.name,
    }
    armor_class = _armor_class(character, worked_ac_ids([character]) if worked is None else worked)
    if armor_class is not None:
        data["AC"] = {"Value": armor_class}
    hp = max_hp(character)
    if hp is not None:
        data["HP"] = {"Value": hp, "Max": hp}
    modifier = initiative_modifier(character)
    if modifier is not None:
        data["InitiativeModifier"] = modifier
        if initiative_advantage(character):
            data["InitiativeAdvantage"] = True
    data["Player"] = "player"
    return data


def combatants_json(club, characters):
    worked = worked_ac_ids(characters)
    return json.dumps(
        [combatant(club, c, worked) for c in characters], separators=(",", ":"), ensure_ascii=False
    )


def _row(character, group, worked, *, numbers=True):
    modifier = initiative_modifier(character) if numbers else None
    armor_class = _armor_class(character, worked)
    hp = max_hp(character) if numbers else character.max_hp
    return {
        "character": character,
        "group": group,
        "level": character.level if character.level is not None else sheet.DASH,
        "ac": armor_class if armor_class is not None else sheet.DASH,
        "max_hp": hp if hp is not None else sheet.DASH,
        "initiative": sheet.format_modifier(modifier),
        "ac_missing": armor_class is None,
        "hp_missing": hp is None,
        "initiative_missing": modifier is None,
        "initiative_advantage": modifier is not None and initiative_advantage(character),
    }


def picker_rows(club, session, *, numbers=True):
    """Active characters as rows: Yes first, then Maybe, then everyone else."""
    answers = dict(PlayerRSVP.objects.filter(session=session).values_list("member_id", "answer"))
    rows = []
    characters = active_characters(club, session)
    if numbers:
        build.preload_builds(characters)
        worn.preload_worn(characters)
    worked = worked_ac_ids(characters) if numbers else set()
    for character in characters:
        answer = answers.get(character.owner_id)
        if answer == PlayerRSVP.Answer.YES:
            group = ROW_YES
        elif answer == PlayerRSVP.Answer.MAYBE:
            group = ROW_MAYBE
        else:
            group = ROW_OTHER
        rows.append(_row(character, group, worked, numbers=numbers))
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
