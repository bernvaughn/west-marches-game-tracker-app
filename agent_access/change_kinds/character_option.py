"""The character_option_create and character_option_update change kinds.

One module holds both kinds. They cover species, classes and backgrounds and
follow the same rules as the club admin pages. Only a club admin's connection
may propose them.
"""

from . import register
from .base import ChangeInvalid, ChangeKind, ChangeNotUndoable, DiffRow, fmt_value

OPTION_TYPES = ("species", "classes", "backgrounds")
MAX_NAME = 60
MAX_SORT = 2147483647
CHANGED_MESSAGE = "This option changed since it was proposed. Open it again and re-propose."


def _kind(slug):
    from character_options.kinds import KINDS

    return KINDS[slug]


def option_fields(slug, option) -> dict:
    """The option state used for `before`, `applied` and every stale check."""
    return {
        "option_type": slug,
        "option_id": option.pk,
        "name": option.name,
        "sort_order": option.sort_order,
        "is_active": option.is_active,
    }


def find_option(club, slug, option_id):
    """Return the club's option of that type, or None."""
    return _kind(slug).model.objects.for_club(club).filter(pk=option_id).first()


def _is_whole(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _name_taken(club, slug, name, exclude_pk=None) -> bool:
    qs = _kind(slug).model.objects.for_club(club).filter(name__iexact=name)
    if exclude_pk is not None:
        qs = qs.exclude(pk=exclude_pk)
    return qs.exists()


def _taken_message(slug, name) -> str:
    return f"A {_kind(slug).singular.lower()} named {name} already exists."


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
    if not _is_whole(value) or not 0 <= value <= MAX_SORT:
        errors["sort_order"] = f"Sort order must be a whole number from 0 to {MAX_SORT}."
        return False
    return True


def _check_type(raw, errors):
    if not isinstance(raw, str) or raw not in OPTION_TYPES:
        errors["option_type"] = f"Option type must be one of: {', '.join(OPTION_TYPES)}."
        return None
    return raw


def _fail(errors):
    raise ChangeInvalid(next(iter(errors.values())), errors=errors)


def _unknown(raw, allowed, errors):
    unknown = set(raw.keys()) - allowed
    if unknown:
        errors["unknown"] = f"Unknown fields: {', '.join(sorted(unknown))}"


# --- create ---


def validate_create(club, raw: dict) -> dict:
    """Validate a create payload; collect every error and raise once."""
    errors = {}
    _unknown(raw, {"option_type", "name", "sort_order"}, errors)
    slug = _check_type(raw.get("option_type"), errors)
    name = _check_name(raw.get("name"), errors)
    if name and slug and _name_taken(club, slug, name):
        errors["name"] = _taken_message(slug, name)
    if "sort_order" in raw:
        _check_sort(raw["sort_order"], errors)
    if errors:
        _fail(errors)
    cleaned = {"option_type": slug, "name": name}
    if "sort_order" in raw:
        cleaned["sort_order"] = raw["sort_order"]
    return cleaned


def snapshot_create(club, cleaned: dict) -> dict:
    return {}


def apply_create(change, actor):
    payload = change.effective_payload
    slug = payload["option_type"]
    name = payload["name"]
    if _name_taken(change.club, slug, name):
        msg = _taken_message(slug, name)
        raise ChangeInvalid(msg, errors={"name": msg})
    from character_options.services import create_option

    option = create_option(slug, change.club, name)
    if payload.get("sort_order") is not None:
        option.sort_order = payload["sort_order"]
        option.save(update_fields=["sort_order"])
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
    if option_fields(slug, option) != change.applied:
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
        DiffRow("Sort order", "—", "End of list" if sort_order is None else str(sort_order)),
        DiffRow("Active", "—", "Yes"),
    ]
    if payload["option_type"] == "classes":
        rows.append(DiffRow("Subclass choice", "—", f"{payload.get('name')} Subclass at level 3"))
    return rows


# --- update ---


def validate_update(club, raw: dict) -> dict:
    """Validate an update payload; collect every error and raise once."""
    errors = {}
    _unknown(raw, {"option_type", "option_id", "name", "sort_order", "is_active"}, errors)
    slug = _check_type(raw.get("option_type"), errors)

    option_id = raw.get("option_id")
    option = None
    if not _is_whole(option_id):
        errors["option_id"] = "Option id must be a whole number."
    elif slug:
        option = find_option(club, slug, option_id)
        if option is None:
            errors["option_id"] = (
                f"No {_kind(slug).singular.lower()} with id {option_id} in this club."
            )

    fields = [f for f in ("name", "sort_order", "is_active") if f in raw]
    if not fields:
        errors["fields"] = "Give at least one of name, sort_order or is_active."

    cleaned_values = {}
    if "name" in raw:
        name = _check_name(raw["name"], errors)
        if name is not None:
            cleaned_values["name"] = name
            if slug and option is not None and _name_taken(club, slug, name, option.pk):
                errors["name"] = _taken_message(slug, name)
    if "sort_order" in raw and _check_sort(raw["sort_order"], errors):
        cleaned_values["sort_order"] = raw["sort_order"]
    if "is_active" in raw:
        if isinstance(raw["is_active"], bool):
            cleaned_values["is_active"] = raw["is_active"]
        else:
            errors["is_active"] = "Active must be true or false."

    if not errors and option is not None:
        current = option_fields(slug, option)
        if all(current[k] == v for k, v in cleaned_values.items()):
            errors["fields"] = "Nothing would change."
    if errors:
        _fail(errors)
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
    if option_fields(slug, option) != change.before:
        raise ChangeInvalid(CHANGED_MESSAGE)
    name = payload.get("name")
    if name is not None:
        if _name_taken(change.club, slug, name, option.pk):
            msg = _taken_message(slug, name)
            raise ChangeInvalid(msg, errors={"name": msg})
        from character_options.services import rename_option

        rename_option(slug, option, name)
    _set_flags(option, payload)
    change.applied = option_fields(slug, option)
    change.target = option
    return option


def _set_flags(option, values: dict) -> None:
    fields = []
    for key in ("sort_order", "is_active"):
        if values.get(key) is not None:
            setattr(option, key, values[key])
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
    if option_fields(slug, option) != change.applied:
        raise ChangeNotUndoable("The option was edited after it was approved")
    before = change.before
    if _name_taken(change.club, slug, before["name"], option.pk):
        raise ChangeNotUndoable(
            f"The old name is now taken. {_taken_message(slug, before['name'])}"
        )
    rename_option(slug, option, before["name"])
    _set_flags(option, before)


def _yes_no(value) -> str:
    return "Yes" if value else "No"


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
            DiffRow("Active", _yes_no(before.get("is_active")), _yes_no(payload["is_active"]))
        )
    return rows


character_option_create = ChangeKind(
    key="character_option_create",
    label="Add character option",
    validate=validate_create,
    snapshot=snapshot_create,
    apply=apply_create,
    undo=undo_create,
    diff=diff_create,
    club_admin_only=True,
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
)

register(character_option_create)
register(character_option_update)
