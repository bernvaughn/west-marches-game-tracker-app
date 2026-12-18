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
    if character.pk in worked:
        return sheet.combat_numbers(character)["ac"]
    return character.armor_class


def combatant(club, character, worked=None):
    """One Improved Initiative combatant. Blank numbers are left out. No player data."""
    data = {
        "Id": f"{club.slug}-character-{character.pk}",
        "Name": character.name,
    }
    armor_class = _armor_class(character, worked_ac_ids([character]) if worked is None else worked)
    if armor_class is not None:
        data["AC"] = {"Value": armor_class}
    if character.max_hp is not None:
        data["HP"] = {"Value": character.max_hp, "Max": character.max_hp}
    modifier = initiative_modifier(character)
    if modifier is not None:
        data["InitiativeModifier"] = modifier
    data["Player"] = "player"
    return data


def combatants_json(club, characters):
    worked = worked_ac_ids(characters)
    return json.dumps(
        [combatant(club, c, worked) for c in characters], separators=(",", ":"), ensure_ascii=False
    )


def _row(character, group, worked):
    modifier = initiative_modifier(character)
    armor_class = _armor_class(character, worked)
    return {
        "character": character,
        "group": group,
        "level": character.level if character.level is not None else sheet.DASH,
        "ac": armor_class if armor_class is not None else sheet.DASH,
        "max_hp": character.max_hp if character.max_hp is not None else sheet.DASH,
        "initiative": sheet.format_modifier(modifier),
        "ac_missing": armor_class is None,
        "hp_missing": character.max_hp is None,
        "initiative_missing": modifier is None,
    }


def picker_rows(club, session):
    """Active characters as rows: Yes first, then Maybe, then everyone else."""
    answers = dict(PlayerRSVP.objects.filter(session=session).values_list("member_id", "answer"))
    rows = []
    characters = active_characters(club, session)
    worked = worked_ac_ids(characters)
    for character in characters:
        answer = answers.get(character.owner_id)
        if answer == PlayerRSVP.Answer.YES:
            group = ROW_YES
        elif answer == PlayerRSVP.Answer.MAYBE:
            group = ROW_MAYBE
        else:
            group = ROW_OTHER
        rows.append(_row(character, group, worked))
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
