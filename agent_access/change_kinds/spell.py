"""The spell_create and spell_update change kinds (A104).

They add and edit the club's spells with the same rules as the club admin pages.
A spell name is unique per club within an edition: a 2014 and a 2024 spell may share
a name, and a "both" spell clashes with every edition. Nothing is ever deleted on
apply. Only a club admin's connection may propose them.
"""

import json

from django.core.exceptions import ValidationError
from django.db.models import Max

from character_options.editions import BOTH, clash_q, edition_label
from character_options.srd_edits import note_srd_edit

from . import register
from .base import ChangeInvalid, ChangeKind, ChangeNotUndoable, DiffRow, fmt_value
from .edition_names import clash_message, clean_edition, pending_payloads, state_matches

KIND_CREATE = "spell_create"
LABEL_CREATE = "Add spell"
KIND_UPDATE = "spell_update"
LABEL_UPDATE = "Update spell"

MAX_CLASSES = 20
CHANGED_MESSAGE = "This spell changed since it was proposed. Open it again and re-propose."
_TEXT_FIELDS = (
    "name",
    "school",
    "casting_time",
    "range",
    "material",
    "duration",
    "attack",
    "save_ability",
    "damage_dice",
    "damage_type",
    "description",
    "scaling_by",
    "scaling_text",
)
_BOOL_FIELDS = ("verbal", "somatic", "concentration", "ritual")
_VALUE_FIELDS = (
    "name",
    "level",
    "school",
    "casting_time",
    "range",
    "verbal",
    "somatic",
    "material",
    "duration",
    "concentration",
    "ritual",
    "classes",
    "attack",
    "save_ability",
    "damage_dice",
    "damage_type",
    "description",
    "scaling_by",
    "scaling_table",
    "scaling_text",
    "sort_order",
)
_UPDATE_FIELDS = (*_VALUE_FIELDS, "edition", "is_active")
_MODEL_FIELDS = tuple(f for f in _UPDATE_FIELDS if f != "classes")
_LABELS = {
    "casting_time": "Casting time",
    "save_ability": "Save",
    "damage_dice": "Damage dice",
    "damage_type": "Damage type",
    "scaling_by": "Scaling by",
    "scaling_table": "Scaling table",
    "scaling_text": "Scaling text",
    "sort_order": "Sort order",
    "is_active": "Active",
}
MAX_SORT = 2147483647


def spell_fields(spell) -> dict:
    """The spell state used for `before`, `applied` and every stale check."""
    out = {"spell_id": spell.pk}
    for key in _MODEL_FIELDS:
        value = getattr(spell, key)
        out[key] = dict(value or {}) if key == "scaling_table" else value
    out["classes"] = sorted(spell.classes.values_list("pk", flat=True))
    return out


def find_spell(club, spell_id):
    from spells.models import Spell

    return Spell.objects.for_club(club).filter(pk=spell_id).first()


def _is_whole(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _fail(errors):
    raise ChangeInvalid(next(iter(errors.values())), errors=errors)


def _label(key) -> str:
    return _LABELS.get(key, key.replace("_", " ").capitalize())


def _clash(club, name, edition, exclude_pk=None):
    """Return the first spell that clashes with `name` in `edition`, or None."""
    from spells.models import Spell

    qs = Spell.objects.for_club(club).filter(name__iexact=name).filter(clash_q(edition))
    if exclude_pk is not None:
        qs = qs.exclude(pk=exclude_pk)
    return qs.first()


def _taken_message(name, edition) -> str:
    return clash_message("spell", name, "", edition)


def _raise_if_taken(club, name, edition, exclude_pk=None) -> None:
    row = _clash(club, name, edition, exclude_pk)
    if row is not None:
        msg = _taken_message(name, row.edition)
        raise ChangeInvalid(msg, errors={"name": msg})


def _resolve_classes(club, raw, errors):
    """Return the sorted class ids for a list of class ids or names, or None on error."""
    from character_options.models import CharacterClass

    if not isinstance(raw, list):
        errors["classes"] = "Classes must be a list of class ids or names."
        return None
    if len(raw) > MAX_CLASSES:
        errors["classes"] = f"Give at most {MAX_CLASSES} classes."
        return None
    rows = list(CharacterClass.objects.for_club(club))
    by_id = {c.pk: c for c in rows}
    by_name = {c.name.lower(): c for c in rows}
    ids, bad = set(), []
    for item in raw:
        if _is_whole(item):
            found = by_id.get(item)
        elif isinstance(item, str):
            found = by_name.get(item.strip().lower())
        else:
            found = None
        if found is None:
            bad.append(str(item))
        else:
            ids.add(found.pk)
    if bad:
        errors["classes"] = f"No class in this club for: {', '.join(bad)}."
        return None
    return sorted(ids)


def _check_types(club, raw, errors) -> dict:
    """Check the type of each field present in `raw`; return the typed values."""
    values = {}
    for key in _TEXT_FIELDS:
        if key in raw:
            if not isinstance(raw[key], str):
                errors[key] = f"{_label(key)} must be text."
            else:
                values[key] = raw[key].strip() if key == "name" else raw[key]
    for key in (*_BOOL_FIELDS, "is_active"):
        if key in raw:
            if isinstance(raw[key], bool):
                values[key] = raw[key]
            else:
                errors[key] = f"{_label(key)} must be true or false."
    if "level" in raw:
        if _is_whole(raw["level"]):
            values["level"] = raw["level"]
        else:
            errors["level"] = "Level must be a whole number from 0 to 9."
    if "sort_order" in raw:
        value = raw["sort_order"]
        if _is_whole(value) and 0 <= value <= MAX_SORT:
            values["sort_order"] = value
        else:
            errors["sort_order"] = f"Sort order must be a whole number from 0 to {MAX_SORT}."
    if "scaling_table" in raw:
        if isinstance(raw["scaling_table"], dict):
            values["scaling_table"] = raw["scaling_table"]
        else:
            errors["scaling_table"] = "Scaling table must be an object with columns and rows."
    if "classes" in raw:
        ids = _resolve_classes(club, raw["classes"], errors)
        if ids is not None:
            values["classes"] = ids
    return values


def _model_check_ok(errors) -> bool:
    """True when no error stops the model check. A class or unknown-field error does not."""
    return not set(errors) - {"classes", "unknown", "fields"}


def _model_check(club, values, errors, row=None) -> None:
    """Run the model's own checks on the effective spell and add each message to `errors`.

    The effective spell is the row (for an update) with `values` laid over it. The model
    lower-cases the damage formula; the cleaned form goes back into `values`.
    """
    from spells.models import Spell

    base = {k: v for k, v in spell_fields(row).items() if k in _MODEL_FIELDS} if row else {}
    base.update({k: v for k, v in values.items() if k in _MODEL_FIELDS})
    base.setdefault("edition", BOTH)
    spell = Spell(club=club, **base)
    try:
        spell.full_clean(
            exclude=["club", "sort_order"], validate_unique=False, validate_constraints=False
        )
    except ValidationError as exc:
        for key, messages in exc.message_dict.items():
            if key == "__all__":
                key = "fields"
            errors.setdefault(key, " ".join(messages))
        return
    if "damage_dice" in values:
        values["damage_dice"] = spell.damage_dice


def _check_name_clash(club, values, errors, row=None) -> None:
    """Add a name error when the effective name and edition clash with a spell."""
    if "name" in errors or "edition" in errors:
        return
    if "name" not in values and "edition" not in values:
        return
    name = values.get("name", row.name if row else None)
    edition = values.get("edition", row.edition if row else BOTH)
    clash = _clash(club, name, edition, row.pk if row else None)
    if clash is not None:
        errors["name"] = _taken_message(name, clash.edition)


def _class_names(ids) -> str:
    from character_options.models import CharacterClass

    if not ids:
        return "None"
    names = dict(CharacterClass.objects.filter(pk__in=ids).values_list("pk", "name"))
    return ", ".join(names.get(pk, f"#{pk}") for pk in ids)


def _yes_no(value) -> str:
    return "Yes" if value else "No"


def _show(key, value) -> str:
    if key == "classes":
        return _class_names(value or [])
    if key in (*_BOOL_FIELDS, "is_active"):
        return _yes_no(value)
    if key == "scaling_table":
        return json.dumps(value, separators=(",", ":")) if value else "—"
    if key == "edition":
        return edition_label(value)
    return fmt_value(value)


# --- create ---


def validate_create(club, raw: dict) -> dict:
    """Validate a create payload; collect every error and raise once."""
    errors = {}
    unknown = set(raw) - {*_VALUE_FIELDS, "edition"}
    if unknown:
        errors["unknown"] = f"Unknown fields: {', '.join(sorted(unknown))}"
    for key in ("name", "level"):
        if key not in raw:
            errors[key] = f"{_label(key)} is required."
    values = _check_types(club, raw, errors)
    if "name" in values and not values["name"]:
        errors["name"] = "Name is required."
    edition = clean_edition(raw.get("edition"), errors)
    if edition is not None:
        values["edition"] = edition
    if _model_check_ok(errors):
        _model_check(club, values, errors)
    _check_name_clash(club, values, errors)
    if errors:
        _fail(errors)
    return values


def snapshot_create(club, cleaned: dict) -> dict:
    return {}


def _classes_gone(club, ids) -> list:
    from character_options.models import CharacterClass

    found = set(
        CharacterClass.objects.for_club(club).filter(pk__in=ids).values_list("pk", flat=True)
    )
    return [pk for pk in ids if pk not in found]


def _refuse_missing_classes(club, ids) -> None:
    gone = _classes_gone(club, ids)
    if gone:
        listed = ", ".join(str(pk) for pk in gone)
        msg = f"A class no longer exists (id {listed}). Open the spell again and re-propose."
        raise ChangeInvalid(msg, errors={"classes": msg})


def apply_create(change, actor):
    from spells.models import Spell

    payload = change.effective_payload
    name = payload["name"]
    edition = payload.get("edition", BOTH)
    _raise_if_taken(change.club, name, edition)
    class_ids = payload.get("classes", [])
    _refuse_missing_classes(change.club, class_ids)
    sort_order = payload.get("sort_order")
    if sort_order is None:
        top = Spell.objects.for_club(change.club).aggregate(m=Max("sort_order"))["m"]
        sort_order = (top or 0) + 10
    fields = {key: payload[key] for key in _MODEL_FIELDS if key in payload and key != "sort_order"}
    fields.pop("edition", None)
    spell = Spell.objects.create(
        club=change.club, sort_order=sort_order, edition=edition, is_srd=False, **fields
    )
    spell.classes.set(class_ids)
    change.applied = spell_fields(spell)
    change.target = spell
    return spell


def undo_create(change, actor) -> None:
    from spells.models import GRANTED_SPELL_DELETE_MESSAGE

    from ..models import ProposedChange

    if change.status != ProposedChange.Status.APPROVED:
        raise ChangeNotUndoable("Only approved changes can be undone")
    spell = find_spell(change.club, (change.applied or {}).get("spell_id"))
    if spell is None:
        raise ChangeNotUndoable("The spell no longer exists")
    if not state_matches(spell_fields(spell), change.applied):
        raise ChangeNotUndoable("The spell was edited after it was added")
    if spell.grants.exists():
        raise ChangeNotUndoable(GRANTED_SPELL_DELETE_MESSAGE)
    if spell.picks.exists():
        raise ChangeNotUndoable("Characters have picked this spell")
    spell.delete()


def diff_create(change) -> list[DiffRow]:
    payload = change.effective_payload or {}
    rows = [DiffRow("Name", "—", fmt_value(payload.get("name")))]
    rows.append(DiffRow("Edition", "—", edition_label(payload.get("edition", BOTH))))
    for key in _VALUE_FIELDS:
        if key == "name" or key not in payload:
            continue
        rows.append(DiffRow(_label(key), "—", _show(key, payload[key])))
    if "sort_order" not in payload:
        rows.append(DiffRow("Sort order", "—", "End of list"))
    rows.append(DiffRow("Active", "—", "Yes"))
    return rows


# --- update ---


def validate_update(club, raw: dict) -> dict:
    """Validate an update payload; collect every error and raise once."""
    errors = {}
    unknown = set(raw) - {"spell_id", *_UPDATE_FIELDS}
    if unknown:
        errors["unknown"] = f"Unknown fields: {', '.join(sorted(unknown))}"
    spell_id = raw.get("spell_id")
    spell = None
    if not _is_whole(spell_id):
        errors["spell_id"] = "Spell id must be a whole number."
    else:
        spell = find_spell(club, spell_id)
        if spell is None:
            errors["spell_id"] = f"No spell with id {spell_id} in this club."
    if not any(f in raw for f in _UPDATE_FIELDS):
        errors["fields"] = "Give at least one field to change."
    values = _check_types(club, raw, errors)
    if "name" in values and not values["name"]:
        errors["name"] = "Name is required."
    if raw.get("edition") is not None:
        edition = clean_edition(raw["edition"], errors)
        if edition is not None:
            values["edition"] = edition
    if spell is not None:
        if _model_check_ok(errors):
            _model_check(club, values, errors, spell)
        _check_name_clash(club, values, errors, spell)
    if not errors and spell is not None:
        current = spell_fields(spell)
        if all(current[k] == v for k, v in values.items()):
            errors["fields"] = "Nothing would change."
    if errors:
        _fail(errors)
    return {"spell_id": spell_id, **values}


def snapshot_update(club, cleaned: dict) -> dict:
    spell = find_spell(club, cleaned["spell_id"])
    return spell_fields(spell) if spell else {}


def _save_fields(spell, values: dict) -> None:
    fields = []
    for key in _MODEL_FIELDS:
        if values.get(key) is not None:
            setattr(spell, key, values[key])
            fields.append(key)
    changed_srd = note_srd_edit(spell)
    if "classes" in values:
        old = sorted(spell.classes.values_list("pk", flat=True))
        if old != sorted(values["classes"]):
            spell.classes.set(values["classes"])
            if spell.is_srd and not spell.srd_edited:
                spell.srd_edited = True
                changed_srd = True
    if changed_srd:
        fields.append("srd_edited")
    if fields:
        spell.save(update_fields=fields)


def apply_update(change, actor):
    payload = change.effective_payload
    spell = find_spell(change.club, payload["spell_id"])
    if spell is None:
        raise ChangeInvalid(f"No spell with id {payload['spell_id']}.")
    if not state_matches(spell_fields(spell), change.before):
        raise ChangeInvalid(CHANGED_MESSAGE)
    if "name" in payload or "edition" in payload:
        _raise_if_taken(
            change.club,
            payload.get("name", spell.name),
            payload.get("edition", spell.edition),
            spell.pk,
        )
    if "classes" in payload:
        _refuse_missing_classes(change.club, payload["classes"])
    _save_fields(spell, payload)
    change.applied = spell_fields(spell)
    change.target = spell
    return spell


def undo_update(change, actor) -> None:
    from ..models import ProposedChange

    if change.status != ProposedChange.Status.APPROVED:
        raise ChangeNotUndoable("Only approved changes can be undone")
    spell = find_spell(change.club, change.effective_payload["spell_id"])
    if spell is None:
        raise ChangeNotUndoable("The spell no longer exists")
    if not state_matches(spell_fields(spell), change.applied):
        raise ChangeNotUndoable("The spell was edited after it was approved")
    before = change.before
    old_edition = before.get("edition", spell.edition)
    clash = _clash(change.club, before["name"], old_edition, spell.pk)
    if clash is not None:
        message = _taken_message(before["name"], clash.edition)
        raise ChangeNotUndoable(f"The old name is now taken. {message}")
    restore = {k: v for k, v in before.items() if k != "spell_id"}
    if "classes" in restore and _classes_gone(change.club, restore["classes"]):
        restore.pop("classes")
    _save_fields(spell, restore)


def diff_update(change) -> list[DiffRow]:
    payload = change.effective_payload or {}
    before = change.before or {}
    old_name = before.get("name")
    rows = [DiffRow("Name", fmt_value(old_name), fmt_value(payload.get("name", old_name)))]
    for key in _UPDATE_FIELDS:
        if key == "name" or key not in payload:
            continue
        old = _show(key, before[key]) if key in before else "—"
        rows.append(DiffRow(_label(key), old, _show(key, payload[key])))
    return rows


def _row_name_edition(cleaned, row):
    name = cleaned.get("name", row.name if row else None)
    edition = cleaned.get("edition", row.edition if row else BOTH)
    return name, edition


def _pending_clash(club, cleaned, exclude_ids) -> dict:
    """Return a name error when another pending spell proposal holds the name and edition."""
    from spells.models import Spell

    if "name" not in cleaned and "edition" not in cleaned:
        return {}
    own = find_spell(club, cleaned["spell_id"]) if "spell_id" in cleaned else None
    if "spell_id" in cleaned and own is None:
        return {}
    name, edition = _row_name_edition(cleaned, own)
    if not name:
        return {}
    for _pk, kind, payload in pending_payloads(club, (KIND_CREATE, KIND_UPDATE), exclude_ids):
        if kind == KIND_UPDATE:
            if "name" not in payload and "edition" not in payload:
                continue
            if payload.get("spell_id") == cleaned.get("spell_id"):
                continue
            row = Spell.objects.for_club(club).filter(pk=payload.get("spell_id")).first()
            if row is None:
                continue
            other_name, other_edition = _row_name_edition(payload, row)
        else:
            other_name = payload.get("name")
            other_edition = payload.get("edition", BOTH)
        if not isinstance(other_name, str) or other_name.strip().lower() != name.lower():
            continue
        if BOTH in (edition, other_edition) or edition == other_edition:
            return {"name": clash_message("spell", name, "in a pending proposal", other_edition)}
    return {}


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
    )
)
