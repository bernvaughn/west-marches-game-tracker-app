"""The GM table roster: the rows, the sort and the saving rules. Never changes a sheet."""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models.functions import Lower

from accounts.permissions import can_see_email, can_see_gm_details
from accounts.scoping import club_queryset
from character_ac import unworn
from character_build.build import preload_builds
from play_sessions.models import SessionAttendance
from play_sessions.tables import table_characters
from player_characters.classes import prefetch_classes
from player_characters.models import Character
from player_characters.sheet import combat_numbers, initiative_label
from player_characters.templatetags.character_tags import appearance_line
from player_characters.views.character_slips import slip_queryset

from .models import RosterRow
from .views_table_sheets import likely_character_ids, session_character_ids

CONDITIONS = [
    ("blinded", "Blinded"),
    ("charmed", "Charmed"),
    ("deafened", "Deafened"),
    ("exhaustion", "Exhaustion"),
    ("frightened", "Frightened"),
    ("grappled", "Grappled"),
    ("incapacitated", "Incapacitated"),
    ("invisible", "Invisible"),
    ("paralyzed", "Paralyzed"),
    ("petrified", "Petrified"),
    ("poisoned", "Poisoned"),
    ("prone", "Prone"),
    ("restrained", "Restrained"),
    ("stunned", "Stunned"),
    ("unconscious", "Unconscious"),
]
GUEST_ROWS = 4
INITIATIVE_RANGE = (-99, 99)
HP_MAX = 9999
NOTES_MAX = 200
LABEL_MAX = 60
_CONDITION_KEYS = {key for key, _ in CONDITIONS}


def table_key(table):
    """The key under which a table's rows are saved. 0 is the whole session."""
    return table.pk if table is not None else 0


def _table_ids(session, table):
    """Characters seated at the table, else the likely ones not seated at another table."""
    seated = set(table_characters(table).values_list("pk", flat=True))
    if seated:
        return seated
    elsewhere = set(
        SessionAttendance.objects.filter(session=session, played=True)
        .exclude(table=table)
        .values_list("character_id", flat=True)
    )
    return likely_character_ids(session) - elsewhere


def roster_characters(request, session, ids=None, table=None):
    """Guest GMs see only current seats, even with explicit ids or saved rows."""
    if not can_see_gm_details(request.user, request.club):
        if table is None:
            return []
        return list(
            prefetch_classes(club_queryset(request, Character))
            .present()
            .filter(pk__in=table_characters(table).values("pk"))
            .select_related("owner__user")
            .order_by(Lower("name"))
        )
    qs = slip_queryset(request)
    if ids is not None:
        return list(qs.filter(pk__in=ids))
    if table is not None:
        wanted = _table_ids(session, table) | _saved_ids(session, table.pk)
        return list(qs.filter(pk__in=wanted))
    return list(qs.filter(pk__in=session_character_ids(session) | _saved_ids(session, 0)))


def _saved_ids(session, table_key):
    return set(
        RosterRow.objects.filter(
            session=session, table_key=table_key, character__isnull=False
        ).values_list("character_id", flat=True)
    )


def _player_name(character, request):
    owner = character.owner.user
    show_email = can_see_email(request.user, getattr(request, "club", None))
    if show_email or owner.pk == request.user.pk:
        return owner.display_name or owner.email
    return str(owner)


def _blank_values(saved):
    return {
        "initiative_roll": saved.initiative_roll if saved else None,
        "current_hp": saved.current_hp if saved else None,
        "conditions": list(saved.conditions) if saved else [],
        "notes": saved.notes if saved else "",
    }


def _about(character, show_private):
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


def roster_rows(request, session, characters, table_key=0):
    """One row per character, then the guest rows. Each row has a ``key``."""
    characters = list(characters)
    preload_builds(characters)
    gear_by_pk = unworn.unworn_for(characters)
    saved = {
        r.character_id or f"g{r.guest_slot}": r
        for r in RosterRow.objects.filter(session=session, table_key=table_key)
    }
    show_private = can_see_gm_details(request.user, request.club)
    rows = []
    for c in characters:
        combat = combat_numbers(c)
        row = {
            "key": f"c{c.pk}",
            "guest": False,
            "character": c,
            "name": c.name,
            "about": _about(c, show_private),
            "about_line": c.physical_description.strip().partition("\n")[0],
            "player": _player_name(c, request),
            "class_summary": c.class_summary,
            "level": c.level,
            "ac": combat["ac"],
            "passive_perception": combat["passive_perception"],
            "max_hp": combat["max_hp"],
            "initiative_bonus": combat["initiative"],
            "initiative_label": initiative_label(combat, short=True),
            "speed": combat["speed"],
            "unworn_armour": bool(gear_by_pk.get(c.pk)),
        }
        row.update(_blank_values(saved.get(c.pk)))
        rows.append(row)
    for n in range(1, GUEST_ROWS + 1):
        row = {
            "key": f"g{n}",
            "guest": True,
            "about": [],
            "character": None,
            "name": "",
            "player": "",
            "class_summary": "",
            "level": None,
            "ac": None,
            "passive_perception": None,
            "max_hp": None,
            "initiative_bonus": None,
            "initiative_label": None,
            "speed": None,
            "unworn_armour": False,
        }
        row.update(_blank_values(saved.get(f"g{n}")))
        guest = saved.get(f"g{n}")
        row["name"] = guest.label if guest else ""
        rows.append(row)
    return rows


def sort_by_initiative(rows):
    """Roll high first, ties by bonus then name. No roll follows in name order. Guests last."""

    def key(row):
        name = (row["name"] or "").casefold()
        if row["guest"] and row["initiative_roll"] is None:
            return (2, 0, 0, name, row["key"])
        if row["initiative_roll"] is None:
            return (1, 0, 0, name, row["key"])
        bonus = row["initiative_bonus"]
        return (
            0,
            -row["initiative_roll"],
            -(bonus if bonus is not None else -999),
            name,
            row["key"],
        )

    return sorted(rows, key=key)


def _parse_key(key, allowed_ids):
    """Return (character_id, guest_slot) for a row key, or raise ValidationError."""
    try:
        kind, number = key[:1], int(key[1:])
    except (TypeError, ValueError):
        raise ValidationError("Unknown roster row.") from None
    if kind == "c":
        if allowed_ids is None or number not in allowed_ids:
            raise ValidationError("That character is not on this roster.")
        return number, None
    if kind == "g" and 1 <= number <= GUEST_ROWS:
        return None, number
    raise ValidationError("Unknown roster row.")


def _lookup(session, table_key, character_id, guest_slot):
    return {
        "session": session,
        "table_key": table_key,
        "character_id": character_id,
        "guest_slot": guest_slot,
    }


def _locked_row(session, table_key, character_id, guest_slot, member):
    """Get or create the row, locked for the update."""
    where = _lookup(session, table_key, character_id, guest_slot)
    if character_id is not None:
        char = Character.objects.filter(pk=character_id, club_id=session.club_id).exists()
        if not char:
            raise ValidationError("That character is not on this roster.")
    RosterRow.objects.get_or_create(**where, defaults={"updated_by": member})
    return RosterRow.objects.select_for_update().get(**where)


def _int_or_none(raw, low, high, what):
    text = str(raw if raw is not None else "").strip()
    if text == "":
        return None
    try:
        value = int(text)
    except ValueError:
        raise ValidationError(f"{what} must be a whole number.") from None
    if not low <= value <= high:
        raise ValidationError(f"{what} must be from {low} to {high}.")
    return value


def _clean(field, raw, guest):
    if field == "initiative":
        return "initiative_roll", _int_or_none(raw, *INITIATIVE_RANGE, "Initiative")
    if field == "current_hp":
        return "current_hp", _int_or_none(raw, 0, HP_MAX, "Hit points")
    if field == "conditions":
        values = [raw] if isinstance(raw, str) else list(raw or [])
        bad = [v for v in values if v not in _CONDITION_KEYS]
        if bad:
            raise ValidationError("Unknown condition.")
        return "conditions", [k for k, _ in CONDITIONS if k in values]
    if field in ("notes", "label"):
        if field == "label" and not guest:
            raise ValidationError("Only a guest row has a label.")
        text = str(raw or "").replace("\r", " ").replace("\n", " ").strip()
        limit = NOTES_MAX if field == "notes" else LABEL_MAX
        if len(text) > limit or "\x00" in text:
            raise ValidationError(f"Keep it to {limit} characters.")
        return field, text
    raise ValidationError("Unknown roster field.")


def save_field(session, key, field, raw, member, allowed_ids, table_key=0):
    """Save one field of one row. Raises ValidationError on bad input."""
    character_id, guest_slot = _parse_key(key, allowed_ids)
    column, value = _clean(field, raw, guest_slot is not None)
    with transaction.atomic():
        row = _locked_row(session, table_key, character_id, guest_slot, member)
        setattr(row, column, value)
        row.updated_by = member
        row.save(update_fields=[column, "updated_by", "updated_at"])
    return value


def change_hp(session, key, delta, max_hp, member, allowed_ids, table_key=0):
    """Add ``delta`` to the hit points, never below 0. Returns the new value."""
    character_id, guest_slot = _parse_key(key, allowed_ids)
    try:
        delta = int(delta)
    except (TypeError, ValueError):
        raise ValidationError("Hit points must change by a whole number.") from None
    with transaction.atomic():
        row = _locked_row(session, table_key, character_id, guest_slot, member)
        start = row.current_hp
        if start is None:
            start = 0 if guest_slot is not None else (max_hp or 0)
        row.current_hp = min(max(start + delta, 0), HP_MAX)
        row.updated_by = member
        row.save(update_fields=["current_hp", "updated_by", "updated_at"])
    return row.current_hp


def clear(session, table_key=0):
    """Blank the tracked values of one session and table. Keeps the rows."""
    return RosterRow.objects.filter(session=session, table_key=table_key).update(
        initiative_roll=None, current_hp=None, conditions=[], notes="", label=""
    )
