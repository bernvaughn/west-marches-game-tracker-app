"""The feat_create and feat_update change kinds (A78).

They add and edit the club's feats and follow the same rules as the club admin
pages. A feat name is unique per club within an edition (A85): a 2014 and a 2024
feat may share a name, and a "both" feat clashes with every edition. Nothing is
ever deleted on apply. Only a club admin's connection may
propose them.
"""

from django.db.models import Max

from character_options.editions import BOTH, EDITION_2014, EDITION_2024, clash_q, edition_label
from character_options.srd_edits import note_srd_edit

from . import register
from .base import ChangeInvalid, ChangeKind, ChangeNotUndoable, DiffRow, fmt_value
from .edition_names import (
    clash_message,
    clean_edition,
    hidden_pick_count,
    pending_payloads,
    state_matches,
)

KIND_CREATE = "feat_create"
LABEL_CREATE = "Add feat"
KIND_UPDATE = "feat_update"
LABEL_UPDATE = "Update feat"

MAX_NAME = 60
MAX_SORT = 2147483647
CHANGED_MESSAGE = "This feat changed since it was proposed. Open it again and re-propose."
_VALUE_FIELDS = (
    "name",
    "category",
    "prerequisite",
    "repeatable",
    "description",
    "sort_order",
    "effects",
)
_UPDATE_FIELDS = (*_VALUE_FIELDS, "edition", "is_active")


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
        "effects": list(feat.effects or []),
        "edition": feat.edition,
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


def _clash(club, name, edition, exclude_pk=None):
    """Return the first feat that clashes with `name` in `edition`, or None."""
    from character_options.models import Feat

    qs = Feat.objects.for_club(club).filter(name__iexact=name).filter(clash_q(edition))
    if exclude_pk is not None:
        qs = qs.exclude(pk=exclude_pk)
    return qs.first()


def _taken_message(name, edition) -> str:
    return clash_message("feat", name, "", edition)


def _raise_if_taken(club, name, edition, exclude_pk=None) -> None:
    row = _clash(club, name, edition, exclude_pk)
    if row is not None:
        msg = _taken_message(name, row.edition)
        raise ChangeInvalid(msg, errors={"name": msg})


def _check_values(raw, errors) -> dict:
    """Check the fields present in `raw`; return the cleaned ones."""
    from character_options import effects, rules

    values = {}
    if "effects" in raw:
        normalized = effects.normalize(raw["effects"])
        messages = effects.effect_errors(normalized, source_kind="feat")
        if messages:
            errors["effects"] = " ".join(messages)
        else:
            values["effects"] = normalized
    if "name" in raw:
        name = raw["name"]
        if not isinstance(name, str) or not name.strip():
            errors["name"] = "Name is required."
        elif len(name.strip()) > MAX_NAME:
            errors["name"] = f"Name exceeds {MAX_NAME} characters."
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


def _check_name_clash(club, values, errors, row=None) -> None:
    """Add a name error when the effective name and edition clash with a feat."""
    if "name" in errors or "edition" in errors:
        return
    if "name" not in values and "edition" not in values:
        return
    name = values.get("name", row.name if row else None)
    edition = values.get("edition", row.edition if row else BOTH)
    clash = _clash(club, name, edition, row.pk if row else None)
    if clash is not None:
        errors["name"] = _taken_message(name, clash.edition)


def _effects_text(items) -> str:
    from character_options import effects

    if not items:
        return "None"
    return "; ".join(effects.describe(e) for e in items)


def _yes_no(value) -> str:
    return "Yes" if value else "No"


def _category_label(key) -> str:
    from character_options import rules

    return dict(rules.FEAT_CATEGORIES).get(key, fmt_value(key))


# --- create ---


def validate_create(club, raw: dict) -> dict:
    """Validate a create payload; collect every error and raise once."""
    errors = {}
    _unknown(raw, {*_VALUE_FIELDS, "edition"}, errors)
    if "name" not in raw:
        errors["name"] = "Name is required."
    values = _check_values(raw, errors)
    edition = clean_edition(raw.get("edition"), errors)
    if edition is not None:
        values["edition"] = edition
    _check_name_clash(club, values, errors)
    if errors:
        _fail(errors)
    return values


def snapshot_create(club, cleaned: dict) -> dict:
    return {}


def apply_create(change, actor):
    from character_options.models import Feat

    payload = change.effective_payload
    name = payload["name"]
    edition = payload.get("edition", BOTH)
    _raise_if_taken(change.club, name, edition)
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
        effects=payload.get("effects", []),
        edition=edition,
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
    if not state_matches(feat_fields(feat), change.applied):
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
        DiffRow("Edition", "—", edition_label(payload.get("edition", BOTH))),
        DiffRow("Category", "—", _category_label(payload.get("category", "general"))),
        DiffRow("Prerequisite", "—", fmt_value(payload.get("prerequisite"))),
        DiffRow("Repeatable", "—", _yes_no(payload.get("repeatable", False))),
        DiffRow("Description", "—", fmt_value(payload.get("description"))),
        DiffRow("Sort order", "—", "End of list" if sort_order is None else str(sort_order)),
        DiffRow("Effects", "—", _effects_text(payload.get("effects"))),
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
    values = _check_values(raw, errors)
    if raw.get("edition") is not None:
        edition = clean_edition(raw["edition"], errors)
        if edition is not None:
            values["edition"] = edition
    if feat is not None:
        _check_name_clash(club, values, errors, feat)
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
    if note_srd_edit(feat):
        fields.append("srd_edited")
    if fields:
        feat.save(update_fields=fields)


def apply_update(change, actor):
    payload = change.effective_payload
    feat = find_feat(change.club, payload["feat_id"])
    if feat is None:
        raise ChangeInvalid(f"No feat with id {payload['feat_id']}.")
    if not state_matches(feat_fields(feat), change.before):
        raise ChangeInvalid(CHANGED_MESSAGE)
    if "name" in payload or "edition" in payload:
        _raise_if_taken(
            change.club,
            payload.get("name", feat.name),
            payload.get("edition", feat.edition),
            feat.pk,
        )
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
    if not state_matches(feat_fields(feat), change.applied):
        raise ChangeNotUndoable("The feat was edited after it was approved")
    before = change.before
    old_edition = before.get("edition", feat.edition)
    clash = _clash(change.club, before["name"], old_edition, feat.pk)
    if clash is not None:
        message = _taken_message(before["name"], clash.edition)
        raise ChangeNotUndoable(f"The old name is now taken. {message}")
    _save_fields(feat, before)


def diff_update(change) -> list[DiffRow]:
    payload = change.effective_payload or {}
    before = change.before or {}
    old_name = before.get("name")
    rows = [DiffRow("Name", fmt_value(old_name), fmt_value(payload.get("name", old_name)))]
    if "edition" in payload:
        old = before.get("edition")
        rows.append(
            DiffRow(
                "Edition",
                edition_label(old) if "edition" in before else "—",
                edition_label(payload["edition"]),
            )
        )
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
    if "effects" in payload:
        rows.append(
            DiffRow(
                "Effects",
                _effects_text(before.get("effects")),
                _effects_text(payload["effects"]),
            )
        )
    if "is_active" in payload:
        rows.append(
            DiffRow("Active", _yes_no(before.get("is_active")), _yes_no(payload["is_active"]))
        )
    return rows


def _row_name_edition(cleaned, row):
    name = cleaned.get("name", row.name if row else None)
    edition = cleaned.get("edition", row.edition if row else BOTH)
    return name, edition


def _pending_clash(club, cleaned, exclude_ids) -> dict:
    """Return a name error when another pending feat proposal holds the name and edition."""
    from character_options.models import Feat

    if "name" not in cleaned and "edition" not in cleaned:
        return {}
    own = find_feat(club, cleaned["feat_id"]) if "feat_id" in cleaned else None
    if "feat_id" in cleaned and own is None:
        return {}
    name, edition = _row_name_edition(cleaned, own)
    if not name:
        return {}
    for _pk, kind, payload in pending_payloads(club, (KIND_CREATE, KIND_UPDATE), exclude_ids):
        if kind == KIND_UPDATE:
            if "name" not in payload and "edition" not in payload:
                continue
            if payload.get("feat_id") == cleaned.get("feat_id"):
                continue
            row = Feat.objects.for_club(club).filter(pk=payload.get("feat_id")).first()
            if row is None:
                continue
            other_name, other_edition = _row_name_edition(payload, row)
        else:
            other_name = payload.get("name")
            other_edition = payload.get("edition", BOTH)
        if not isinstance(other_name, str) or other_name.strip().lower() != name.lower():
            continue
        if BOTH in (edition, other_edition) or edition == other_edition:
            return {"name": clash_message("feat", name, "in a pending proposal", other_edition)}
    return {}


def _warnings(change) -> list[str]:
    """Warn when an edition change hides a feat that characters picked."""
    payload = change.effective_payload or {}
    new = payload.get("edition")
    if new is None:
        return []
    feat = find_feat(change.club, payload.get("feat_id"))
    if feat is None or new == feat.edition:
        return []
    count = hidden_pick_count(feat, new)
    if not count:
        return []
    hidden = EDITION_2014 if new == EDITION_2024 else EDITION_2024
    who = "1 character" if count == 1 else f"{count} characters"
    return [
        f"{who} on {hidden} rules picked this. They keep it, "
        f"but new {hidden} characters will not see it."
    ]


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
        pending_clash=_pending_clash,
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
        pending_clash=_pending_clash,
        warnings=_warnings,
    )
)
