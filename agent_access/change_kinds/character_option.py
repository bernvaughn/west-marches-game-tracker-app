"""The character_option_create and character_option_update change kinds.

One module holds both kinds. They cover species, classes and backgrounds and
follow the same rules as the club admin pages. Only a club admin's connection
may propose them.
"""

from character_options import movement
from character_options.editions import BOTH, covers, edition_label
from character_options.forms import (
    MAX_PROMPT_CHARS,
    MAX_PROMPTS,
    RANGE_LIMITS,
    RANGE_PAIRS,
    clean_prompt_lines,
    range_pair_error,
)
from character_options.models import HIT_DICE, PROMPT_FIELDS
from character_options.srd_edits import RANGE_FIELDS, note_srd_values
from player_characters.appearance import format_height, format_weight

from . import register
from .base import (
    ChangeInvalid,
    ChangeKind,
    ChangeNotUndoable,
    DiffRow,
    fail,
    fmt_value,
    is_whole,
    note_unknown,
    yes_no,
)
from .edition_names import clash_message, clean_edition, pending_payloads, state_matches

OPTION_TYPES = ("species", "classes", "backgrounds")
HIT_DIE_VALUES = {value for value, _label in HIT_DICE}
MAX_NAME = 60
MAX_SORT = 2147483647
SPECIES_KEYS = ("speed", "sizes", "speeds")
RANGE_KEYS = RANGE_FIELDS
PROMPT_KEYS = tuple(PROMPT_FIELDS.values())
PROMPT_LABELS = {
    "personality_traits_prompts": "Personality trait prompt",
    "ideals_prompts": "Ideal prompt",
    "bonds_prompts": "Bond prompt",
    "flaws_prompts": "Flaw prompt",
}
CHANGED_MESSAGE = "This option changed since it was proposed. Open it again and re-propose."


def _kind(slug):
    from character_options.kinds import KINDS

    return KINDS[slug]


def option_fields(slug, option) -> dict:
    """The option state used for `before`, `applied` and every stale check."""
    fields = {
        "option_type": slug,
        "option_id": option.pk,
        "name": option.name,
        "sort_order": option.sort_order,
        "is_active": option.is_active,
        "edition": option.edition,
    }
    if slug == "classes":
        fields["hit_die"] = option.hit_die
    if slug == "species":
        fields["speed"] = option.speed
        fields["sizes"] = list(option.sizes or [])
        fields["speeds"] = dict(option.speeds or {})
        for key in RANGE_KEYS:
            fields[key] = getattr(option, key)
    if slug == "backgrounds":
        for field, key in PROMPT_FIELDS.items():
            fields[key] = option.prompt_lines(field)
    return fields


def find_option(club, slug, option_id):
    """Return the club's option of that type, or None."""
    return _kind(slug).model.objects.for_club(club).filter(pk=option_id).first()


def _name_holder(club, slug, name, exclude_pk=None):
    """Return the club's row that holds the name in any edition, or None."""
    qs = _kind(slug).model.objects.for_club(club).filter(name__iexact=name)
    if exclude_pk is not None:
        qs = qs.exclude(pk=exclude_pk)
    return qs.first()


def _taken_message(slug, name, holder) -> str:
    return clash_message(_kind(slug).singular.lower(), name, "", holder.edition)


def _uncovered(option, new_edition) -> list:
    """Return the features and subclasses that `new_edition` would not cover."""
    rows = list(option.features.all())
    if hasattr(option, "subclasses"):
        rows += list(option.subclasses.all())
    return [row for row in rows if not covers(new_edition, row.edition)]


def _coverage_message(option, new_edition, rows) -> str:
    names = [f"{row.name} ({edition_label(row.edition).lower()})" for row in rows[:5]]
    more = f" and {len(rows) - 5} more" if len(rows) > 5 else ""
    return (
        f"{option.name} cannot change to {edition_label(new_edition)}. "
        f"{len(rows)} features or subclasses have another edition: {', '.join(names)}{more}."
    )


def _check_name(raw, errors):
    """Return the cleaned name, or None after adding an error."""
    if not isinstance(raw, str):
        errors["name"] = "Name is required."
        return None
    name = raw.strip()
    if not name:
        errors["name"] = "Name is required."
        return None
    if len(name) > MAX_NAME:
        errors["name"] = f"Name exceeds {MAX_NAME} characters."
        return None
    return name


def _check_sort(value, errors):
    if not is_whole(value) or not 0 <= value <= MAX_SORT:
        errors["sort_order"] = f"Sort order must be a whole number from 0 to {MAX_SORT}."
        return False
    return True


def _check_type(raw, errors):
    if not isinstance(raw, str) or raw not in OPTION_TYPES:
        errors["option_type"] = f"Option type must be one of: {', '.join(OPTION_TYPES)}."
        return None
    return raw


def _check_hit_die(slug, raw, errors):
    """Return ``(ok, value)``. Blank clears the die to None."""
    if slug != "classes":
        errors["hit_die"] = "Only a class has a hit die."
        return False, None
    if raw is None or raw == "":
        return True, None
    if isinstance(raw, str) and raw.strip().isdigit():
        raw = int(raw.strip())
    if not is_whole(raw) or raw not in HIT_DIE_VALUES:
        errors["hit_die"] = "Hit die must be 6, 8, 10 or 12, or blank to clear."
        return False, None
    return True, raw


def _check_species_fields(slug, raw, errors) -> dict:
    """Return the cleaned species keys found in `raw`; add one error per bad key."""
    cleaned = {}
    for key, noun in (("speed", "a walking speed"), ("sizes", "sizes"), ("speeds", "other speeds")):
        if key not in raw:
            continue
        if slug != "species":
            errors[key] = f"Only a species has {noun}."
            continue
        value = raw[key]
        if key == "speed":
            if value is None or value == "":
                cleaned[key] = None
                continue
            if isinstance(value, str) and value.strip().isdigit():
                value = int(value.strip())
            if not is_whole(value) or not 0 <= value <= movement.MAX_FEET:
                errors[key] = (
                    f"Speed must be a whole number of feet from 0 to {movement.MAX_FEET}, "
                    "or blank to clear."
                )
                continue
            cleaned[key] = value
            continue
        try:
            clean = movement.clean_sizes if key == "sizes" else movement.clean_speeds
            cleaned[key] = clean(value)
        except ValueError as exc:
            errors[key] = str(exc)
    return cleaned


def _check_range_fields(slug, raw, errors, option=None) -> dict:
    """Return the cleaned usual range keys found in `raw`; add one error per bad key."""
    cleaned = {}
    for key in RANGE_KEYS:
        if key not in raw:
            continue
        noun = "height" if "height" in key else "weight"
        if slug != "species":
            errors[key] = f"Only a species has a usual {noun}."
            continue
        value = raw[key]
        if value is None or value == "":
            cleaned[key] = None
            continue
        if isinstance(value, str) and value.strip().isdigit():
            value = int(value.strip())
        maximum = RANGE_LIMITS[key]
        if not is_whole(value) or not 1 <= value <= maximum:
            unit = "inches" if noun == "height" else "pounds"
            errors[key] = (
                f"Usual {noun} must be a whole number of {unit} from 1 to {maximum}, "
                "or blank to clear."
            )
            continue
        cleaned[key] = value
    if slug != "species":
        return cleaned
    for noun, low, high in RANGE_PAIRS:
        if low not in raw and high not in raw:
            continue
        if low in errors or high in errors:
            continue
        values = [
            cleaned[key] if key in cleaned else getattr(option, key, None) for key in (low, high)
        ]
        found = range_pair_error(noun, *values)
        if found:
            errors[low if found[0] == "low" else high] = found[1]
    return cleaned


def _check_prompt_fields(slug, raw, errors) -> dict:
    """Return the cleaned prompt lists found in `raw`; add one error per bad key."""
    cleaned = {}
    for key in PROMPT_KEYS:
        if key not in raw:
            continue
        if slug != "backgrounds":
            errors[key] = "Only a background has idea prompts."
            continue
        value = raw[key]
        if not isinstance(value, list) or not all(isinstance(line, str) for line in value):
            errors[key] = (
                f"Send a list of at most {MAX_PROMPTS} prompts, each a string "
                f"of {MAX_PROMPT_CHARS} characters or fewer. [] clears it."
            )
        elif any("\n" in line or "\r" in line for line in value):
            errors[key] = "Put each prompt in its own list item."
        else:
            try:
                cleaned[key] = clean_prompt_lines(value)
            except ValueError as exc:
                errors[key] = str(exc)
    return cleaned


def _speed_text(value) -> str:
    return "Not set" if value is None else f"{value} ft"


def _sizes_text(value) -> str:
    return movement.size_text(value) or "Not set"


def _speeds_text(value) -> str:
    parts = []
    for kind, label in movement.SPEED_KINDS:
        feet = (value or {}).get(kind)
        if feet is None:
            continue
        parts.append(
            f"{label} equal to walking speed" if feet == movement.WALK else f"{label} {feet} ft"
        )
    return ", ".join(parts) or "None"


def _die_text(value) -> str:
    return "Not set" if value is None else f"d{value}"


def _range_text(noun, low, high) -> str:
    if low is None or high is None:
        return "Not set"
    fmt = format_height if noun == "height" else format_weight
    return f"{fmt(low)} to {fmt(high)}"


def _range_row(noun, before, payload, low, high):
    """Return ``(label, before_text, after_text)`` for one usual range."""
    old = (before.get(low), before.get(high))
    new = (payload.get(low, old[0]), payload.get(high, old[1]))
    return f"Usual {noun}", _range_text(noun, *old), _range_text(noun, *new)


def _prompt_rows(key, old, new) -> list[DiffRow]:
    rows = []
    for index in range(max(len(old), len(new))):
        before = old[index] if index < len(old) else "None"
        after = new[index] if index < len(new) else "None"
        rows.append(DiffRow(f"{PROMPT_LABELS[key]} {index + 1}", before, after))
    return rows or [DiffRow(f"{PROMPT_LABELS[key]}s", "None", "None")]


# --- create ---


def validate_create(club, raw: dict) -> dict:
    """Validate a create payload; collect every error and raise once."""
    errors = {}
    note_unknown(
        raw,
        {
            "option_type",
            "name",
            "sort_order",
            "edition",
            "hit_die",
            *SPECIES_KEYS,
            *RANGE_KEYS,
            *PROMPT_KEYS,
        },
        errors,
    )
    slug = _check_type(raw.get("option_type"), errors)
    name = _check_name(raw.get("name"), errors)
    holder = _name_holder(club, slug, name) if name and slug else None
    if holder is not None:
        errors["name"] = _taken_message(slug, name, holder)
    if "sort_order" in raw:
        _check_sort(raw["sort_order"], errors)
    edition = clean_edition(raw["edition"], errors) if "edition" in raw else None
    hit_die = None
    if "hit_die" in raw:
        _ok, hit_die = _check_hit_die(slug, raw["hit_die"], errors)
    species = _check_species_fields(slug, raw, errors)
    species.update(_check_range_fields(slug, raw, errors))
    species.update(_check_prompt_fields(slug, raw, errors))
    if errors:
        fail(errors)
    cleaned = {"option_type": slug, "name": name}
    if hit_die is not None:
        cleaned["hit_die"] = hit_die
    cleaned.update(species)
    if "edition" in raw:
        cleaned["edition"] = edition
    if "sort_order" in raw:
        cleaned["sort_order"] = raw["sort_order"]
    return cleaned


def snapshot_create(club, cleaned: dict) -> dict:
    return {}


def apply_create(change, actor):
    payload = change.effective_payload
    slug = payload["option_type"]
    name = payload["name"]
    holder = _name_holder(change.club, slug, name)
    if holder is not None:
        msg = _taken_message(slug, name, holder)
        raise ChangeInvalid(msg, errors={"name": msg})
    from character_options.services import create_option

    option = create_option(slug, change.club, name, edition=payload.get("edition", BOTH))
    if payload.get("sort_order") is not None:
        option.sort_order = payload["sort_order"]
        option.save(update_fields=["sort_order"])
    if payload.get("hit_die") is not None:
        option.hit_die = payload["hit_die"]
        option.save(update_fields=["hit_die"])
    extra_keys = [key for key in (*SPECIES_KEYS, *RANGE_KEYS) if key in payload]
    for key in extra_keys:
        setattr(option, key, payload[key])
    prompt_keys = [key for key in PROMPT_KEYS if key in payload]
    for key in prompt_keys:
        setattr(option, key, "\n".join(payload[key]))
    if extra_keys or prompt_keys:
        option.save(update_fields=[*extra_keys, *prompt_keys])
    change.applied = option_fields(slug, option)
    change.target = option
    return option


def undo_create(change, actor) -> None:
    from character_options.services import delete_blockers

    from ..models import ProposedChange

    if change.status != ProposedChange.Status.APPROVED:
        raise ChangeNotUndoable("Only approved changes can be undone")
    slug = change.effective_payload["option_type"]
    option_id = (change.applied or {}).get("option_id")
    option = find_option(change.club, slug, option_id)
    if option is None:
        raise ChangeNotUndoable("The option no longer exists")
    if not state_matches(option_fields(slug, option), change.applied):
        raise ChangeNotUndoable("The option was edited after it was added")
    blocked = delete_blockers(slug, option)
    if blocked:
        raise ChangeNotUndoable(blocked)
    option.delete()


def diff_create(change) -> list[DiffRow]:
    payload = change.effective_payload or {}
    kind = _kind(payload["option_type"])
    sort_order = payload.get("sort_order")
    rows = [
        DiffRow("Type", "—", kind.singular),
        DiffRow("Name", "—", fmt_value(payload.get("name"))),
        DiffRow("Edition", "—", edition_label(payload.get("edition", BOTH))),
        DiffRow("Sort order", "—", "End of list" if sort_order is None else str(sort_order)),
        DiffRow("Active", "—", "Yes"),
    ]
    if payload["option_type"] == "classes":
        rows.append(DiffRow("Hit die", "—", _die_text(payload.get("hit_die"))))
        rows.append(DiffRow("Subclass choice", "—", f"{payload.get('name')} Subclass at level 3"))
    if payload["option_type"] == "species":
        rows.append(DiffRow("Speed", "—", _speed_text(payload.get("speed"))))
        rows.append(DiffRow("Size", "—", _sizes_text(payload.get("sizes"))))
        rows.append(DiffRow("Other speeds", "—", _speeds_text(payload.get("speeds"))))
        for noun, low, high in RANGE_PAIRS:
            rows.append(DiffRow(*_range_row(noun, {}, payload, low, high)))
    for key in PROMPT_KEYS:
        if key in payload:
            rows.extend(_prompt_rows(key, [], payload[key]))
    return rows


# --- update ---


def validate_update(club, raw: dict) -> dict:
    """Validate an update payload; collect every error and raise once."""
    errors = {}
    note_unknown(
        raw,
        {
            "option_type",
            "option_id",
            "name",
            "sort_order",
            "is_active",
            "edition",
            "hit_die",
            *SPECIES_KEYS,
            *RANGE_KEYS,
            *PROMPT_KEYS,
        },
        errors,
    )
    slug = _check_type(raw.get("option_type"), errors)

    option_id = raw.get("option_id")
    option = None
    if not is_whole(option_id):
        errors["option_id"] = "Option id must be a whole number."
    elif slug:
        option = find_option(club, slug, option_id)
        if option is None:
            errors["option_id"] = (
                f"No {_kind(slug).singular.lower()} with id {option_id} in this club."
            )

    names = (
        "name",
        "sort_order",
        "is_active",
        "edition",
        "hit_die",
        *SPECIES_KEYS,
        *RANGE_KEYS,
        *PROMPT_KEYS,
    )
    if not any(f in raw for f in names):
        errors["fields"] = (
            "Give at least one of name, sort_order, is_active, edition, hit_die, "
            "speed, sizes or speeds, a usual height or weight, or an idea prompt list."
        )

    cleaned_values = {}
    if "name" in raw:
        name = _check_name(raw["name"], errors)
        if name is not None:
            cleaned_values["name"] = name
            holder = _name_holder(club, slug, name, option.pk) if slug and option else None
            if holder is not None:
                errors["name"] = _taken_message(slug, name, holder)
    if "sort_order" in raw and _check_sort(raw["sort_order"], errors):
        cleaned_values["sort_order"] = raw["sort_order"]
    if "is_active" in raw:
        if isinstance(raw["is_active"], bool):
            cleaned_values["is_active"] = raw["is_active"]
        else:
            errors["is_active"] = "Active must be true or false."
    if "hit_die" in raw:
        ok, hit_die = _check_hit_die(slug, raw["hit_die"], errors)
        if ok:
            cleaned_values["hit_die"] = hit_die
    cleaned_values.update(_check_species_fields(slug, raw, errors))
    cleaned_values.update(_check_range_fields(slug, raw, errors, option))
    cleaned_values.update(_check_prompt_fields(slug, raw, errors))
    if "edition" in raw:
        edition = clean_edition(raw["edition"], errors)
        if edition is not None:
            cleaned_values["edition"] = edition
            if option is not None and edition != option.edition:
                rows = _uncovered(option, edition)
                if rows:
                    errors["edition"] = _coverage_message(option, edition, rows)

    if not errors and option is not None:
        current = option_fields(slug, option)
        if all(current.get(k) == v for k, v in cleaned_values.items()):
            errors["fields"] = "Nothing would change."
    if errors:
        fail(errors)
    return {"option_type": slug, "option_id": option_id, **cleaned_values}


def snapshot_update(club, cleaned: dict) -> dict:
    option = find_option(club, cleaned["option_type"], cleaned["option_id"])
    return option_fields(cleaned["option_type"], option) if option else {}


def apply_update(change, actor):
    payload = change.effective_payload
    slug = payload["option_type"]
    option = find_option(change.club, slug, payload["option_id"])
    if option is None:
        raise ChangeInvalid(f"No {_kind(slug).singular.lower()} with id {payload['option_id']}.")
    if not state_matches(option_fields(slug, option), change.before):
        raise ChangeInvalid(CHANGED_MESSAGE)
    edition = payload.get("edition")
    if edition is not None and edition != option.edition:
        rows = _uncovered(option, edition)
        if rows:
            msg = _coverage_message(option, edition, rows)
            raise ChangeInvalid(msg, errors={"edition": msg})
    name = payload.get("name")
    seeded = {
        key: payload[key]
        for key in ("edition", "hit_die", *SPECIES_KEYS, *RANGE_KEYS, *PROMPT_KEYS)
        if key in payload
    }
    if edition is None:
        seeded.pop("edition", None)
    if name is not None:
        seeded["name"] = name
    flagged = note_srd_values(option, seeded)
    if name is not None:
        holder = _name_holder(change.club, slug, name, option.pk)
        if holder is not None:
            msg = _taken_message(slug, name, holder)
            raise ChangeInvalid(msg, errors={"name": msg})
        from character_options.services import rename_option

        rename_option(slug, option, name)
    _set_flags(option, payload, flagged)
    change.applied = option_fields(slug, option)
    change.target = option
    return option


def _set_flags(option, values: dict, flagged=False) -> None:
    fields = ["srd_edited"] if flagged else []
    for key in ("sort_order", "is_active", "edition"):
        if values.get(key) is not None:
            setattr(option, key, values[key])
            fields.append(key)
    for key in ("hit_die", *SPECIES_KEYS, *RANGE_KEYS):
        if key in values:
            setattr(option, key, values[key])
            fields.append(key)
    for key in PROMPT_KEYS:
        if key in values:
            setattr(option, key, "\n".join(values[key]))
            fields.append(key)
    if fields:
        option.save(update_fields=fields)


def undo_update(change, actor) -> None:
    from character_options.services import rename_option

    from ..models import ProposedChange

    if change.status != ProposedChange.Status.APPROVED:
        raise ChangeNotUndoable("Only approved changes can be undone")
    slug = change.effective_payload["option_type"]
    option = find_option(change.club, slug, change.effective_payload["option_id"])
    if option is None:
        raise ChangeNotUndoable("The option no longer exists")
    if not state_matches(option_fields(slug, option), change.applied):
        raise ChangeNotUndoable("The option was edited after it was approved")
    before = change.before
    holder = _name_holder(change.club, slug, before["name"], option.pk)
    if holder is not None:
        raise ChangeNotUndoable(
            f"The old name is now taken. {_taken_message(slug, before['name'], holder)}"
        )
    old_edition = before.get("edition")
    if old_edition is not None and old_edition != option.edition:
        rows = _uncovered(option, old_edition)
        if rows:
            raise ChangeNotUndoable(_coverage_message(option, old_edition, rows))
    rename_option(slug, option, before["name"])
    _set_flags(option, before)


def diff_update(change) -> list[DiffRow]:
    payload = change.effective_payload or {}
    before = change.before or {}
    kind = _kind(payload["option_type"])
    old_name = before.get("name")
    rows = [
        DiffRow("Type", kind.singular, kind.singular),
        DiffRow("Name", fmt_value(old_name), fmt_value(payload.get("name", old_name))),
    ]
    if "sort_order" in payload:
        rows.append(
            DiffRow("Sort order", fmt_value(before.get("sort_order")), str(payload["sort_order"]))
        )
    if "is_active" in payload:
        rows.append(
            DiffRow("Active", yes_no(before.get("is_active")), yes_no(payload["is_active"]))
        )
    if "edition" in payload:
        rows.append(
            DiffRow(
                "Edition",
                edition_label(before.get("edition", BOTH)),
                edition_label(payload["edition"]),
            )
        )
    if "hit_die" in payload:
        rows.append(
            DiffRow("Hit die", _die_text(before.get("hit_die")), _die_text(payload["hit_die"]))
        )
    for key, label, text in (
        ("speed", "Speed", _speed_text),
        ("sizes", "Size", _sizes_text),
        ("speeds", "Other speeds", _speeds_text),
    ):
        if key in payload:
            rows.append(DiffRow(label, text(before.get(key)), text(payload[key])))
    for noun, low, high in RANGE_PAIRS:
        if low in payload or high in payload:
            rows.append(DiffRow(*_range_row(noun, before, payload, low, high)))
    for key in PROMPT_KEYS:
        if key in payload:
            rows.extend(_prompt_rows(key, before.get(key) or [], payload[key]))
    return rows


def _pending_clash(club, cleaned, exclude_ids) -> dict:
    name = cleaned.get("name")
    if not name:
        return {}
    for _pk, _kind_key, payload in pending_payloads(
        club, ("character_option_create", "character_option_update"), exclude_ids
    ):
        other = payload.get("name")
        if (
            payload.get("option_type") == cleaned["option_type"]
            and isinstance(other, str)
            and other.lower() == name.lower()
        ):
            noun = _kind(cleaned["option_type"]).singular.lower()
            msg = clash_message(noun, name, "in a pending proposal", payload.get("edition", BOTH))
            return {"name": msg}
    return {}


def _warnings(change) -> list[str]:
    payload = change.effective_payload or {}
    new = payload.get("edition")
    if not new:
        return []
    slug = payload.get("option_type")
    option = find_option(change.club, slug, payload.get("option_id"))
    if option is None:
        return []
    from django.db.models import Q

    from character_build.models import CharacterChoice
    from character_options.editions import club_edition
    from character_options.services import pick_filters
    from player_characters.models import Character

    q = Q(**{_kind(slug).character_fk_field: option})
    if slug == "classes":
        q |= Q(added_classes__character_class=option)
    characters = {c.pk: c for c in Character.objects.filter(club=change.club).filter(q)}
    pick_q, _ = pick_filters(option)
    if pick_q is not None:
        for choice in CharacterChoice.objects.filter(pick_q).select_related("character__club"):
            characters[choice.character_id] = choice.character
    count = sum(1 for c in characters.values() if (c.rules_edition or club_edition(c.club)) != new)
    if not count:
        return []
    other = "2014" if new == "2024" else "2024"
    who = "1 character" if count == 1 else f"{count} characters"
    return [
        f"{who} on {other} rules picked this. "
        f"They keep it, but new {other} characters will not see it."
    ]


character_option_create = ChangeKind(
    key="character_option_create",
    label="Add character option",
    validate=validate_create,
    snapshot=snapshot_create,
    apply=apply_create,
    undo=undo_create,
    diff=diff_create,
    club_admin_only=True,
    pending_clash=_pending_clash,
)

character_option_update = ChangeKind(
    key="character_option_update",
    label="Update character option",
    validate=validate_update,
    snapshot=snapshot_update,
    apply=apply_update,
    undo=undo_update,
    diff=diff_update,
    club_admin_only=True,
    pending_clash=_pending_clash,
    warnings=_warnings,
)

register(character_option_create)
register(character_option_update)
