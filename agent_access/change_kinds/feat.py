"""The feat_create and feat_update change kinds (A78).

They add and edit the club's feats and follow the same rules as the club admin
pages. Nothing is ever deleted on apply. Only a club admin's connection may
propose them.
"""

from django.db.models import Max

from . import register
from .base import ChangeInvalid, ChangeKind, ChangeNotUndoable, DiffRow, fmt_value

KIND_CREATE = "feat_create"
LABEL_CREATE = "Add feat"
KIND_UPDATE = "feat_update"
LABEL_UPDATE = "Update feat"

MAX_NAME = 60
MAX_SORT = 2147483647
CHANGED_MESSAGE = "This feat changed since it was proposed. Open it again and re-propose."
_VALUE_FIELDS = ("name", "category", "prerequisite", "repeatable", "description", "sort_order")
_UPDATE_FIELDS = (*_VALUE_FIELDS, "is_active")


def feat_fields(feat) -> dict:
    """The feat state used for `before`, `applied` and every stale check."""
    return {
        "feat_id": feat.pk,
        "name": feat.name,
        "category": feat.category,
        "prerequisite": feat.prerequisite,
        "repeatable": feat.repeatable,
        "description": feat.description,
        "sort_order": feat.sort_order,
        "is_active": feat.is_active,
    }


def find_feat(club, feat_id):
    from character_options.models import Feat

    return Feat.objects.for_club(club).filter(pk=feat_id).first()


def _is_whole(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _fail(errors):
    raise ChangeInvalid(next(iter(errors.values())), errors=errors)


def _unknown(raw, allowed, errors):
    unknown = set(raw.keys()) - allowed
    if unknown:
        errors["unknown"] = f"Unknown fields: {', '.join(sorted(unknown))}"


def _name_taken(club, name, exclude_pk=None) -> bool:
    from character_options.editions import BOTH, clash_q
    from character_options.models import Feat

    # An update checks against its own edition; a new agent row is "both".
    edition = BOTH
    qs = Feat.objects.for_club(club).filter(name__iexact=name)
    if exclude_pk is not None:
        edition = Feat.objects.filter(pk=exclude_pk).values_list("edition", flat=True).first()
        qs = qs.exclude(pk=exclude_pk)
    return qs.filter(clash_q(edition or BOTH)).exists()


def _taken_message(name) -> str:
    return f"A feat named {name} already exists."


def _check_values(club, raw, errors, exclude_pk=None) -> dict:
    """Check the fields present in `raw`; return the cleaned ones."""
    from character_options import rules

    values = {}
    if "name" in raw:
        name = raw["name"]
        if not isinstance(name, str) or not name.strip():
            errors["name"] = "Name is required."
        elif len(name.strip()) > MAX_NAME:
            errors["name"] = f"Name exceeds {MAX_NAME} characters."
        elif _name_taken(club, name.strip(), exclude_pk):
            errors["name"] = _taken_message(name.strip())
        else:
            values["name"] = name.strip()
    if "category" in raw:
        if isinstance(raw["category"], str) and raw["category"] in rules.FEAT_CATEGORY_KEYS:
            values["category"] = raw["category"]
        else:
            keys = ", ".join(key for key, _label in rules.FEAT_CATEGORIES)
            errors["category"] = f"Category must be one of: {keys}."
    for key, limit in (
        ("prerequisite", rules.PREREQUISITE_MAX),
        ("description", rules.DESCRIPTION_MAX),
    ):
        if key in raw:
            if not isinstance(raw[key], str):
                errors[key] = f"{key.capitalize()} must be text."
            elif len(raw[key]) > limit:
                errors[key] = f"{key.capitalize()} must be {limit} characters or fewer."
            else:
                values[key] = raw[key]
    for key, label in (("repeatable", "Repeatable"), ("is_active", "Active")):
        if key in raw:
            if isinstance(raw[key], bool):
                values[key] = raw[key]
            else:
                errors[key] = f"{label} must be true or false."
    if "sort_order" in raw:
        value = raw["sort_order"]
        if _is_whole(value) and 0 <= value <= MAX_SORT:
            values["sort_order"] = value
        else:
            errors["sort_order"] = f"Sort order must be a whole number from 0 to {MAX_SORT}."
    return values


def _yes_no(value) -> str:
    return "Yes" if value else "No"


def _category_label(key) -> str:
    from character_options import rules

    return dict(rules.FEAT_CATEGORIES).get(key, fmt_value(key))


# --- create ---


def validate_create(club, raw: dict) -> dict:
    """Validate a create payload; collect every error and raise once."""
    errors = {}
    _unknown(raw, {*_VALUE_FIELDS}, errors)
    if "name" not in raw:
        errors["name"] = "Name is required."
    values = _check_values(club, raw, errors)
    if errors:
        _fail(errors)
    return values


def snapshot_create(club, cleaned: dict) -> dict:
    return {}


def apply_create(change, actor):
    from character_options.models import Feat

    payload = change.effective_payload
    name = payload["name"]
    if _name_taken(change.club, name):
        msg = _taken_message(name)
        raise ChangeInvalid(msg, errors={"name": msg})
    sort_order = payload.get("sort_order")
    if sort_order is None:
        top = Feat.objects.for_club(change.club).aggregate(m=Max("sort_order"))["m"]
        sort_order = (top or 0) + 10
    feat = Feat.objects.create(
        club=change.club,
        name=name,
        category=payload.get("category", "general"),
        prerequisite=payload.get("prerequisite", ""),
        repeatable=payload.get("repeatable", False),
        description=payload.get("description", ""),
        sort_order=sort_order,
        is_srd=False,
    )
    change.applied = feat_fields(feat)
    change.target = feat
    return feat


def undo_create(change, actor) -> None:
    from character_options.services import pick_usage

    from ..models import ProposedChange

    if change.status != ProposedChange.Status.APPROVED:
        raise ChangeNotUndoable("Only approved changes can be undone")
    feat = find_feat(change.club, (change.applied or {}).get("feat_id"))
    if feat is None:
        raise ChangeNotUndoable("The feat no longer exists")
    if feat_fields(feat) != change.applied:
        raise ChangeNotUndoable("The feat was edited after it was added")
    picks, history = pick_usage(feat)
    if picks or history:
        raise ChangeNotUndoable("Characters have picked this feat")
    feat.delete()


def diff_create(change) -> list[DiffRow]:
    payload = change.effective_payload or {}
    sort_order = payload.get("sort_order")
    return [
        DiffRow("Name", "—", fmt_value(payload.get("name"))),
        DiffRow("Category", "—", _category_label(payload.get("category", "general"))),
        DiffRow("Prerequisite", "—", fmt_value(payload.get("prerequisite"))),
        DiffRow("Repeatable", "—", _yes_no(payload.get("repeatable", False))),
        DiffRow("Description", "—", fmt_value(payload.get("description"))),
        DiffRow("Sort order", "—", "End of list" if sort_order is None else str(sort_order)),
        DiffRow("Active", "—", "Yes"),
    ]


# --- update ---


def validate_update(club, raw: dict) -> dict:
    """Validate an update payload; collect every error and raise once."""
    errors = {}
    _unknown(raw, {"feat_id", *_UPDATE_FIELDS}, errors)
    feat_id = raw.get("feat_id")
    feat = None
    if not _is_whole(feat_id):
        errors["feat_id"] = "Feat id must be a whole number."
    else:
        feat = find_feat(club, feat_id)
        if feat is None:
            errors["feat_id"] = f"No feat with id {feat_id} in this club."
    if not any(f in raw for f in _UPDATE_FIELDS):
        errors["fields"] = "Give at least one field to change."
    values = _check_values(club, raw, errors, exclude_pk=feat.pk if feat else None)
    if not errors and feat is not None:
        current = feat_fields(feat)
        if all(current[k] == v for k, v in values.items()):
            errors["fields"] = "Nothing would change."
    if errors:
        _fail(errors)
    return {"feat_id": feat_id, **values}


def snapshot_update(club, cleaned: dict) -> dict:
    feat = find_feat(club, cleaned["feat_id"])
    return feat_fields(feat) if feat else {}


def _save_fields(feat, values: dict) -> None:
    fields = []
    for key in _UPDATE_FIELDS:
        if values.get(key) is not None:
            setattr(feat, key, values[key])
            fields.append(key)
    if fields:
        feat.save(update_fields=fields)


def apply_update(change, actor):
    payload = change.effective_payload
    feat = find_feat(change.club, payload["feat_id"])
    if feat is None:
        raise ChangeInvalid(f"No feat with id {payload['feat_id']}.")
    if feat_fields(feat) != change.before:
        raise ChangeInvalid(CHANGED_MESSAGE)
    name = payload.get("name")
    if name is not None and _name_taken(change.club, name, feat.pk):
        msg = _taken_message(name)
        raise ChangeInvalid(msg, errors={"name": msg})
    _save_fields(feat, payload)
    change.applied = feat_fields(feat)
    change.target = feat
    return feat


def undo_update(change, actor) -> None:
    from ..models import ProposedChange

    if change.status != ProposedChange.Status.APPROVED:
        raise ChangeNotUndoable("Only approved changes can be undone")
    feat = find_feat(change.club, change.effective_payload["feat_id"])
    if feat is None:
        raise ChangeNotUndoable("The feat no longer exists")
    if feat_fields(feat) != change.applied:
        raise ChangeNotUndoable("The feat was edited after it was approved")
    before = change.before
    if _name_taken(change.club, before["name"], feat.pk):
        raise ChangeNotUndoable(f"The old name is now taken. {_taken_message(before['name'])}")
    _save_fields(feat, before)


def diff_update(change) -> list[DiffRow]:
    payload = change.effective_payload or {}
    before = change.before or {}
    old_name = before.get("name")
    rows = [DiffRow("Name", fmt_value(old_name), fmt_value(payload.get("name", old_name)))]
    if "category" in payload:
        rows.append(
            DiffRow(
                "Category",
                _category_label(before.get("category")),
                _category_label(payload["category"]),
            )
        )
    for key, label in (("prerequisite", "Prerequisite"), ("description", "Description")):
        if key in payload:
            rows.append(DiffRow(label, fmt_value(before.get(key)), fmt_value(payload[key])))
    if "repeatable" in payload:
        rows.append(
            DiffRow("Repeatable", _yes_no(before.get("repeatable")), _yes_no(payload["repeatable"]))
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
