"""One-time downtime awards for describing a character."""

from django.db import transaction

from accounts.features import feature_enabled

from . import life
from .models import PERSONALITY_FIELDS, Character

APPEARANCE_FLOOR = 20
PERSONALITY_FLOOR = 10


def club_points(club):
    from play_sessions.models import (
        DEFAULT_APPEARANCE_BONUS_POINTS,
        DEFAULT_PERSONALITY_BONUS_POINTS,
        SessionSettings,
    )

    if club.is_archived or not feature_enabled(club, "downtime"):
        return {"appearance": 0, "personality": 0}
    settings = SessionSettings.objects.filter(club=club).first()
    return {
        "appearance": settings.appearance_bonus_points
        if settings
        else DEFAULT_APPEARANCE_BONUS_POINTS,
        "personality": settings.personality_bonus_points
        if settings
        else DEFAULT_PERSONALITY_BONUS_POINTS,
    }


def open_points(character, points=None):
    """Return only bonuses that the owner can still earn."""
    if not life.can_act(character):
        return {}
    if points is None:
        points = club_points(character.club)
    return {
        key: amount
        for key, amount in points.items()
        if amount > 0 and not getattr(character, f"{key}_bonus_given")
    }


def owner_points(character, user):
    return open_points(character) if character.owner.user_id == user.pk else {}


def _lengths(character, key):
    """Return the shortest required text length and its floor. Missing fields count as zero."""
    if key == "appearance":
        if not character.height_in or not character.weight_lb:
            return 0, APPEARANCE_FLOOR
        return len(character.physical_description.strip()), APPEARANCE_FLOOR
    return min(
        len(getattr(character, field).strip()) for field in PERSONALITY_FIELDS
    ), PERSONALITY_FLOOR


PARTS = ("appearance", "personality")


def filled(character, key):
    """Return whether a part reaches the same minimum length that earns its points."""
    length, floor = _lengths(character, key)
    return length >= floor


def parts_left(character):
    return [key for key in PARTS if not filled(character, key)]


def first_anchor(character):
    left = parts_left(character)
    return f"form-{left[0]}" if left else ""


def left_text(character, show_points):
    left = parts_left(character)
    if not left:
        return ""
    text = f"Still to do: {' and '.join(left)}."
    if show_points:
        total = sum(amount for key, amount in open_points(character).items() if key in left)
        if total:
            unit = "point" if total == 1 else "points"
            upto = "up to " if len(left) == 2 else ""
            text += f" Earn {upto}{total} downtime {unit}."
    return text


def short_bonuses(character, points=None):
    short = {}
    for key, amount in open_points(character, points).items():
        length, floor = _lengths(character, key)
        if 0 < length < floor:
            short[key] = amount
    return short


def _note(key, name):
    if key == "appearance":
        return f"Described {name}"
    return f"Filled in the personality of {name}"


@transaction.atomic
def grant(character, user, *, points=None):
    """Lock and check the saved character so each award and its flag commit together."""
    from downtime.services import award

    locked = Character.objects.select_for_update().get(pk=character.pk)
    if locked.owner.user_id != user.pk:
        return []
    given = []
    flags = []
    for key, amount in open_points(locked, points).items():
        length, floor = _lengths(locked, key)
        if length < floor:
            continue
        award(
            locked,
            amount,
            note=_note(key, locked.name),
            by=user,
            kind="award",
            source=f"describe_bonus:{key}:{locked.pk}",
            club=locked.club,
        )
        flag = f"{key}_bonus_given"
        setattr(locked, flag, True)
        flags.append(flag)
        given.append((key, amount))
    if flags:
        locked.save(update_fields=flags)
        for flag in flags:
            setattr(character, flag, True)
    return given


def reward_owner(user, character):
    """Grant the awards and return text to add to the one "Saved" message."""
    points = owner_points(character, user)
    if not points:
        return ""
    given = grant(character, user, points=points)
    text = ""
    if given:
        total = sum(amount for _key, amount in given)
        unit = "point" if total == 1 else "points"
        names = " and ".join(key for key, _amount in given)
        text += f" +{total} downtime {unit}: {names}."
    short = sum(short_bonuses(character, points).values())
    if short:
        unit = "point" if short == 1 else "points"
        text += f" A little more and you earn {short} downtime {unit}."
    return text
