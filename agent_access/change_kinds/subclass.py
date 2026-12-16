"""The subclass_create and subclass_update change kinds (A78).

They add and edit subclasses of a club's classes and follow the same rules as
the club admin pages. Nothing is ever deleted on apply. Only a club admin's
connection may propose them.
"""

from django.db.models import Max

from . import register
from .base import ChangeInvalid, ChangeKind, ChangeNotUndoable, DiffRow, fmt_value

KIND_CREATE = "subclass_create"
LABEL_CREATE = "Add subclass"
KIND_UPDATE = "subclass_update"
LABEL_UPDATE = "Update subclass"

MAX_NAME = 60
MAX_SORT = 2147483647
CHANGED_MESSAGE = "This subclass changed since it was proposed. Open it again and re-propose."


def subclass_fields(sub) -> dict:
    """The subclass state used for `before`, `applied` and every stale check."""
    return {
        "subclass_id": sub.pk,
        "class_id": sub.character_class_id,
        "name": sub.name,
        "description": sub.description,
        "sort_order": sub.sort_order,
        "is_active": sub.is_active,
    }


def find_subclass(club, subclass_id):
    from character_options.models import Subclass

    return Subclass.objects.for_club(club).filter(pk=subclass_id).first()


def _find_class(club, class_id):
    from character_options.models import CharacterClass

    return CharacterClass.objects.for_club(club).filter(pk=class_id).first()


def _is_whole(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _fail(errors):
    raise ChangeInvalid(next(iter(errors.values())), errors=errors)


def _unknown(raw, allowed, errors):
    unknown = set(raw.keys()) - allowed
    if unknown:
        errors["unknown"] = f"Unknown fields: {', '.join(sorted(unknown))}"


def _name_taken(class_id, name, exclude_pk=None) -> bool:
    from character_options.editions import BOTH, clash_q
    from character_options.models import Subclass

    # An update checks against its own edition; a new agent row is "both".
    edition = BOTH
    qs = Subclass.objects.filter(character_class_id=class_id, name__iexact=name)
    if exclude_pk is not None:
        edition = Subclass.objects.filter(pk=exclude_pk).values_list("edition", flat=True).first()
        qs = qs.exclude(pk=exclude_pk)
    return qs.filter(clash_q(edition or BOTH)).exists()


def _taken_message(name) -> str:
    return f"A subclass named {name} already exists in this class."


def _check_name(raw, errors):
    if not isinstance(raw, str) or not raw.strip():
        errors["name"] = "Name is required."
        return None
    name = raw.strip()
    if len(name) > MAX_NAME:
        errors["name"] = f"Name exceeds {MAX_NAME} characters."
        return None
    return name


def _check_description(value, errors):
    from character_options import rules

    if not isinstance(value, str):
        errors["description"] = "Description must be text."
        return None
    if len(value) > rules.DESCRIPTION_MAX:
        errors["description"] = f"Description must be {rules.DESCRIPTION_MAX} characters or fewer."
        return None
    return value


def _check_sort(value, errors) -> bool:
    if not _is_whole(value) or not 0 <= value <= MAX_SORT:
        errors["sort_order"] = f"Sort order must be a whole number from 0 to {MAX_SORT}."
        return False
    return True


def _yes_no(value) -> str:
    return "Yes" if value else "No"


def _sort_text(value) -> str:
    return "End of list" if value is None else str(value)


# --- create ---


def validate_create(club, raw: dict) -> dict:
    """Validate a create payload; collect every error and raise once."""
    errors = {}
    _unknown(raw, {"class_id", "name", "description", "sort_order"}, errors)
    class_id = raw.get("class_id")
    klass = None
    if not _is_whole(class_id):
        errors["class_id"] = "Class id must be a whole number."
    else:
        klass = _find_class(club, class_id)
        if klass is None:
            errors["class_id"] = f"No class with id {class_id} in this club."
    name = _check_name(raw.get("name"), errors)
    if name and klass is not None and _name_taken(klass.pk, name):
        errors["name"] = _taken_message(name)
    description = None
    if "description" in raw:
        description = _check_description(raw["description"], errors)
    if "sort_order" in raw:
        _check_sort(raw["sort_order"], errors)
    if errors:
        _fail(errors)
    cleaned = {"class_id": class_id, "name": name}
    if description is not None:
        cleaned["description"] = description
    if "sort_order" in raw:
        cleaned["sort_order"] = raw["sort_order"]
    return cleaned


def snapshot_create(club, cleaned: dict) -> dict:
    return {}


def apply_create(change, actor):
    from character_options.models import Subclass
    from character_options.services import ensure_subclass_choice

    payload = change.effective_payload
    klass = _find_class(change.club, payload["class_id"])
    if klass is None:
        msg = f"No class with id {payload['class_id']} in this club."
        raise ChangeInvalid(msg, errors={"class_id": msg})
    name = payload["name"]
    if _name_taken(klass.pk, name):
        msg = _taken_message(name)
        raise ChangeInvalid(msg, errors={"name": msg})
    sort_order = payload.get("sort_order")
    if sort_order is None:
        top = Subclass.objects.filter(character_class=klass).aggregate(m=Max("sort_order"))["m"]
        sort_order = (top or 0) + 10
    sub = Subclass.objects.create(
        club=change.club,
        character_class=klass,
        name=name,
        description=payload.get("description", ""),
        sort_order=sort_order,
        is_srd=False,
    )
    ensure_subclass_choice(klass)
    change.applied = subclass_fields(sub)
    change.target = sub
    return sub


def undo_create(change, actor) -> None:
    from character_options.services import pick_usage

    from ..models import ProposedChange

    if change.status != ProposedChange.Status.APPROVED:
        raise ChangeNotUndoable("Only approved changes can be undone")
    sub = find_subclass(change.club, (change.applied or {}).get("subclass_id"))
    if sub is None:
        raise ChangeNotUndoable("The subclass no longer exists")
    if subclass_fields(sub) != change.applied:
        raise ChangeNotUndoable("The subclass was edited after it was added")
    picks, history = pick_usage(sub)
    if picks or history:
        raise ChangeNotUndoable("Characters have picked this subclass")
    if sub.features.exists():
        raise ChangeNotUndoable("The subclass has features. Remove them first.")
    sub.delete()


def diff_create(change) -> list[DiffRow]:
    payload = change.effective_payload or {}
    klass = _find_class(change.club, payload.get("class_id"))
    rows = [
        DiffRow("Class", "—", fmt_value(klass.name if klass else payload.get("class_id"))),
        DiffRow("Name", "—", fmt_value(payload.get("name"))),
        DiffRow("Description", "—", fmt_value(payload.get("description"))),
        DiffRow("Sort order", "—", _sort_text(payload.get("sort_order"))),
        DiffRow("Active", "—", "Yes"),
    ]
    if klass is not None and not klass.features.filter(choice_kind="subclass").exists():
        rows.append(DiffRow("Subclass choice", "—", f"{klass.name} Subclass at level 3"))
    return rows


# --- update ---

_UPDATE_FIELDS = ("name", "description", "sort_order", "is_active")


def validate_update(club, raw: dict) -> dict:
    """Validate an update payload; collect every error and raise once."""
    errors = {}
    _unknown(raw, {"subclass_id", *_UPDATE_FIELDS}, errors)
    subclass_id = raw.get("subclass_id")
    sub = None
    if not _is_whole(subclass_id):
        errors["subclass_id"] = "Subclass id must be a whole number."
    else:
        sub = find_subclass(club, subclass_id)
        if sub is None:
            errors["subclass_id"] = f"No subclass with id {subclass_id} in this club."
    if not any(f in raw for f in _UPDATE_FIELDS):
        errors["fields"] = "Give at least one of name, description, sort_order or is_active."

    values = {}
    if "name" in raw:
        name = _check_name(raw["name"], errors)
        if name is not None:
            values["name"] = name
            if sub is not None and _name_taken(sub.character_class_id, name, sub.pk):
                errors["name"] = _taken_message(name)
    if "description" in raw:
        description = _check_description(raw["description"], errors)
        if description is not None:
            values["description"] = description
    if "sort_order" in raw and _check_sort(raw["sort_order"], errors):
        values["sort_order"] = raw["sort_order"]
    if "is_active" in raw:
        if isinstance(raw["is_active"], bool):
            values["is_active"] = raw["is_active"]
        else:
            errors["is_active"] = "Active must be true or false."

    if not errors and sub is not None:
        current = subclass_fields(sub)
        if all(current[k] == v for k, v in values.items()):
            errors["fields"] = "Nothing would change."
    if errors:
        _fail(errors)
    return {"subclass_id": subclass_id, **values}


def snapshot_update(club, cleaned: dict) -> dict:
    sub = find_subclass(club, cleaned["subclass_id"])
    return subclass_fields(sub) if sub else {}


def _save_fields(sub, values: dict) -> None:
    fields = []
    for key in _UPDATE_FIELDS:
        if values.get(key) is not None:
            setattr(sub, key, values[key])
            fields.append(key)
    if fields:
        sub.save(update_fields=fields)


def apply_update(change, actor):
    payload = change.effective_payload
    sub = find_subclass(change.club, payload["subclass_id"])
    if sub is None:
        raise ChangeInvalid(f"No subclass with id {payload['subclass_id']}.")
    if subclass_fields(sub) != change.before:
        raise ChangeInvalid(CHANGED_MESSAGE)
    name = payload.get("name")
    if name is not None and _name_taken(sub.character_class_id, name, sub.pk):
        msg = _taken_message(name)
        raise ChangeInvalid(msg, errors={"name": msg})
    _save_fields(sub, payload)
    change.applied = subclass_fields(sub)
    change.target = sub
    return sub


def undo_update(change, actor) -> None:
    from ..models import ProposedChange

    if change.status != ProposedChange.Status.APPROVED:
        raise ChangeNotUndoable("Only approved changes can be undone")
    sub = find_subclass(change.club, change.effective_payload["subclass_id"])
    if sub is None:
        raise ChangeNotUndoable("The subclass no longer exists")
    if subclass_fields(sub) != change.applied:
        raise ChangeNotUndoable("The subclass was edited after it was approved")
    before = change.before
    if _name_taken(sub.character_class_id, before["name"], sub.pk):
        raise ChangeNotUndoable(f"The old name is now taken. {_taken_message(before['name'])}")
    _save_fields(sub, before)


def diff_update(change) -> list[DiffRow]:
    payload = change.effective_payload or {}
    before = change.before or {}
    klass = _find_class(change.club, before.get("class_id"))
    old_name = before.get("name")
    rows = [
        DiffRow("Class", fmt_value(klass.name if klass else None), fmt_value(klass and klass.name)),
        DiffRow("Name", fmt_value(old_name), fmt_value(payload.get("name", old_name))),
    ]
    if "description" in payload:
        rows.append(
            DiffRow(
                "Description",
                fmt_value(before.get("description")),
                fmt_value(payload["description"]),
            )
        )
    if "sort_order" in payload:
        rows.append(
            DiffRow("Sort order", fmt_value(before.get("sort_order")), str(payload["sort_order"]))
        )
    if "is_active" in payload:
        rows.append(
            DiffRow("Active", _yes_no(before.get("is_active")), _yes_no(payload["is_active"]))
        )
    return rows


register(
    ChangeKind(
        key=KIND_CREATE,
        label=LABEL_CREATE,
        validate=validate_create,
        snapshot=snapshot_create,
        apply=apply_create,
        undo=undo_create,
        diff=diff_create,
        club_admin_only=True,
    )
)


register(
    ChangeKind(
        key=KIND_UPDATE,
        label=LABEL_UPDATE,
        validate=validate_update,
        snapshot=snapshot_update,
        apply=apply_update,
        undo=undo_update,
        diff=diff_update,
        club_admin_only=True,
    )
)
