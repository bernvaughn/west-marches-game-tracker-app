"""The subclass_create and subclass_update change kinds (A78).

They add and edit subclasses of a club's classes and follow the same rules as
the club admin pages. Nothing is ever deleted on apply. Only a club admin's
connection may propose them.
"""

from django.db import transaction
from django.db.models import Max

from character_options.editions import BOTH, clash_q, covers, edition_label
from character_options.srd_edits import note_srd_edit

from . import option_feature, register
from .base import ChangeInvalid, ChangeKind, ChangeNotUndoable, DiffRow, fmt_value
from .edition_names import (
    clash_message,
    clean_edition,
    hidden_pick_count,
    pending_payloads,
    state_matches,
)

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
        "spell_list_class_id": sub.spell_list_class_id,
        "name": sub.name,
        "edition": sub.edition,
        "description": sub.description,
        "sort_order": sub.sort_order,
        "is_active": sub.is_active,
    }


def find_subclass(club, subclass_id, *, for_update=False):
    from character_options.models import Subclass

    qs = Subclass.objects.for_club(club).filter(pk=subclass_id)
    return (qs.select_for_update() if for_update else qs).first()


def _find_class(club, class_id):
    from character_options.models import CharacterClass

    return CharacterClass.objects.for_club(club).filter(pk=class_id).first()


def _check_spell_list_class(club, class_id, value, errors):
    key = "spell_list_class_id"
    if not _is_whole(value):
        errors[key] = "Spell list class id must be a whole number."
    elif value == 0:
        return None
    elif value == class_id:
        errors[key] = "Use 0 for the class's own spell list."
    elif _find_class(club, value) is None:
        errors[key] = f"No class with id {value} in this club."
    else:
        return value
    return None


def _spell_list_text(club, class_id):
    klass = _find_class(club, class_id) if class_id else None
    return klass.name if klass else f"Class {class_id}" if class_id else "The class's own list"


def _is_whole(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _fail(errors):
    raise ChangeInvalid(next(iter(errors.values())), errors=errors)


def _unknown(raw, allowed, errors):
    unknown = set(raw.keys()) - allowed
    if unknown:
        errors["unknown"] = f"Unknown fields: {', '.join(sorted(unknown))}"


def _clash(class_id, name, edition, exclude_pk=None):
    """Return the first subclass of the class that clashes with `name` in `edition`, or None."""
    from character_options.models import Subclass

    qs = Subclass.objects.filter(character_class_id=class_id, name__iexact=name)
    if exclude_pk is not None:
        qs = qs.exclude(pk=exclude_pk)
    return qs.filter(clash_q(edition)).first()


def _taken_message(name, edition) -> str:
    return clash_message("subclass", name, "in this class", edition)


def _raise_if_taken(class_id, name, edition, exclude_pk=None) -> None:
    row = _clash(class_id, name, edition, exclude_pk)
    if row is not None:
        msg = _taken_message(name, row.edition)
        raise ChangeInvalid(msg, errors={"name": msg})


def _coverage_errors(klass, edition, errors, features=()):
    """Refuse an edition the class, or one of the current features, does not cover."""
    if not covers(klass.edition, edition):
        label = edition_label(klass.edition)
        errors["edition"] = f"This class is for {label}. Its subclasses must be for {label}."
        return
    bad = [f.name for f in features if not covers(edition, f.edition)]
    if bad:
        shown = ", ".join(bad[:3]) + (" and more" if len(bad) > 3 else "")
        errors["edition"] = (
            f"These features are not for {edition_label(edition)}: {shown}. "
            "Change or remove them first."
        )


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


def _clean_features(club, raw, edition, errors) -> list[dict]:
    """Clean the nested features; add every error to `errors`."""
    from agent_access.mcp.limits import MAX_SUBCLASS_FEATURES

    if not isinstance(raw, list):
        errors["features"] = "Features must be a list."
        return []
    if len(raw) > MAX_SUBCLASS_FEATURES:
        errors["features"] = f"A subclass takes at most {MAX_SUBCLASS_FEATURES} features."
        return []
    cleaned = []
    for i, item in enumerate(raw):
        try:
            fields = option_feature.clean_nested_feature(club, None, item, edition)
        except ChangeInvalid as exc:
            name = item.get("name") if isinstance(item, dict) else None
            label = f" ({name})" if isinstance(name, str) and name.strip() else ""
            for key, message in (exc.errors or {"feature": str(exc)}).items():
                errors[f"features[{i}].{key}"] = f"Feature {i + 1}{label}: {message}"
            continue
        cleaned.append(fields)
    seen = []
    for j, fields in enumerate(cleaned):
        name = fields["name"].strip().lower()
        for other_name, other_edition in seen:
            if (
                other_name == name
                and BOTH in (fields["edition"], other_edition)
                or (other_name == name and fields["edition"] == other_edition)
            ):
                errors[f"features[{j}].name"] = (
                    f"Feature {j + 1} ({fields['name']}): two features named {fields['name']} "
                    "clash in one edition."
                )
        seen.append((name, fields["edition"]))
    return cleaned


def validate_create(club, raw: dict) -> dict:
    """Validate a create payload; collect every error and raise once."""
    errors = {}
    _unknown(
        raw,
        {
            "class_id",
            "name",
            "description",
            "sort_order",
            "edition",
            "features",
            "spell_list_class_id",
        },
        errors,
    )
    class_id = raw.get("class_id")
    klass = None
    if not _is_whole(class_id):
        errors["class_id"] = "Class id must be a whole number."
    else:
        klass = _find_class(club, class_id)
        if klass is None:
            errors["class_id"] = f"No class with id {class_id} in this club."
    edition = clean_edition(raw.get("edition"), errors)
    if edition is not None and klass is not None:
        _coverage_errors(klass, edition, errors)
    name = _check_name(raw.get("name"), errors)
    if name and klass is not None and edition is not None:
        row = _clash(klass.pk, name, edition)
        if row is not None:
            errors["name"] = _taken_message(name, row.edition)
    description = None
    if "description" in raw:
        description = _check_description(raw["description"], errors)
    if "sort_order" in raw:
        _check_sort(raw["sort_order"], errors)
    if "spell_list_class_id" in raw:
        _check_spell_list_class(club, class_id, raw["spell_list_class_id"], errors)
    features = []
    if raw.get("features") is not None and edition is not None:
        features = _clean_features(club, raw["features"], edition, errors)
    if errors:
        _fail(errors)
    cleaned = {"class_id": class_id, "name": name, "edition": edition}
    if description is not None:
        cleaned["description"] = description
    if "sort_order" in raw:
        cleaned["sort_order"] = raw["sort_order"]
    if features:
        cleaned["features"] = features
    if "spell_list_class_id" in raw:
        cleaned["spell_list_class_id"] = raw["spell_list_class_id"]
    return cleaned


def snapshot_create(club, cleaned: dict) -> dict:
    return {}


def apply_create(change, actor):
    from character_options.models import FeatureOption, OptionFeature, Subclass
    from character_options.services import ensure_subclass_choice

    payload = change.effective_payload
    klass = _find_class(change.club, payload["class_id"])
    if klass is None:
        msg = f"No class with id {payload['class_id']} in this club."
        raise ChangeInvalid(msg, errors={"class_id": msg})
    name = payload["name"]
    edition = payload.get("edition", BOTH)
    if "edition" in payload:
        errors = {}
        _coverage_errors(klass, edition, errors)
        if errors:
            raise ChangeInvalid(errors["edition"], errors=errors)
    errors = {}
    spell_list_class_id = _check_spell_list_class(
        change.club, klass.pk, payload.get("spell_list_class_id", 0), errors
    )
    if errors:
        _fail(errors)
    _raise_if_taken(klass.pk, name, edition)
    sort_order = payload.get("sort_order")
    if sort_order is None:
        top = Subclass.objects.filter(character_class=klass).aggregate(m=Max("sort_order"))["m"]
        sort_order = (top or 0) + 10
    created = []
    with transaction.atomic():
        sub = Subclass.objects.create(
            club=change.club,
            character_class=klass,
            spell_list_class_id=spell_list_class_id,
            name=name,
            edition=edition,
            description=payload.get("description", ""),
            sort_order=sort_order,
            is_srd=False,
        )
        ensure_subclass_choice(klass)
        for item in payload.get("features") or []:
            fields = {k: item[k] for k in option_feature._SCALAR_KEYS if k in item}
            fields["edition"] = item.get("edition", edition)
            option_feature._recheck(change, sub, fields)
            feature_sort = item.get("sort_order")
            if feature_sort is None:
                feature_sort = option_feature._next_sort("subclasses", sub)
            feature = OptionFeature.objects.create(
                club=change.club,
                subclass=sub,
                **{k: v for k, v in fields.items() if k != "sort_order"},
                sort_order=feature_sort,
            )
            for i, opt in enumerate(item.get("options") or []):
                FeatureOption.objects.create(
                    feature=feature,
                    name=opt["name"],
                    description=opt["description"],
                    effects=opt.get("effects", []),
                    sort_order=i,
                )
            if item.get("spells"):
                errors = {}
                spells = option_feature.clean_spells(
                    change.club,
                    item["spells"],
                    fields,
                    "subclasses",
                    errors,
                    [o["name"] for o in item.get("options") or []],
                )
                if errors:
                    _fail(errors)
                option_feature.replace_spells(feature, spells)
            created.append(feature)
    change.applied = {
        **subclass_fields(sub),
        "features": [option_feature.feature_fields(f) for f in created],
    }
    change.target = sub
    return sub


def undo_create(change, actor) -> None:
    from character_options import services

    from ..models import ProposedChange

    if change.status != ProposedChange.Status.APPROVED:
        raise ChangeNotUndoable("Only approved changes can be undone")
    applied = change.applied or {}
    sub = find_subclass(change.club, applied.get("subclass_id"))
    if sub is None:
        raise ChangeNotUndoable("The subclass no longer exists")
    stored = {k: v for k, v in applied.items() if k != "features"}
    if not state_matches(subclass_fields(sub), stored):
        raise ChangeNotUndoable("The subclass was edited after it was added")
    added = {f["feature_id"]: f for f in applied.get("features", [])}
    features = list(sub.features.all())
    if any(f.pk not in added for f in features):
        raise ChangeNotUndoable("The subclass has features this change did not add")
    for feature in features:
        current = option_feature.feature_fields(feature)
        if not option_feature._matches(current, option_feature._state(added[feature.pk])):
            raise ChangeNotUndoable(f"The feature {feature.name} was edited after it was added")
    picked = [("the subclass", sub)] + [(f"the feature {f.name}", f) for f in features]
    for feature in features:
        picked += [(f"the option {o.name}", o) for o in feature.options.all()]
    for what, obj in picked:
        picks, history = services.pick_usage(obj)
        if picks or history:
            raise ChangeNotUndoable(f"Characters have picked {what}")
    with transaction.atomic():
        for feature in features:
            feature.delete()
        sub.delete()


def _features_text(features) -> str:
    if not features:
        return "—"
    return "1 feature" if len(features) == 1 else f"{len(features)} features"


def diff_create(change) -> list[DiffRow]:
    payload = change.effective_payload or {}
    klass = _find_class(change.club, payload.get("class_id"))
    rows = [
        DiffRow("Class", "—", fmt_value(klass.name if klass else payload.get("class_id"))),
        DiffRow("Name", "—", fmt_value(payload.get("name"))),
        DiffRow("Edition", "—", edition_label(payload.get("edition", BOTH))),
        DiffRow("Description", "—", fmt_value(payload.get("description"))),
        DiffRow("Sort order", "—", _sort_text(payload.get("sort_order"))),
        DiffRow("Active", "—", "Yes"),
        DiffRow("Features", "—", _features_text(payload.get("features"))),
    ]
    if "spell_list_class_id" in payload:
        rows.append(
            DiffRow(
                "Spell list", "—", _spell_list_text(change.club, payload["spell_list_class_id"])
            )
        )
    spell_notes = [
        f"{feature['name']}: {option_feature.spells_text(change.club, feature['spells'])}"
        for feature in payload.get("features", [])
        if feature.get("spells")
    ]
    if spell_notes:
        rows.append(DiffRow("Spells", "—", "; ".join(spell_notes)))
    if klass is not None and not klass.features.filter(choice_kind="subclass").exists():
        rows.append(DiffRow("Subclass choice", "—", f"{klass.name} Subclass at level 3"))
    return rows


# --- update ---

_UPDATE_FIELDS = (
    "name",
    "edition",
    "description",
    "sort_order",
    "is_active",
    "spell_list_class_id",
)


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
        errors["fields"] = (
            "Give at least one of name, edition, description, sort_order, is_active "
            "or spell_list_class_id."
        )

    values = {}
    if "name" in raw:
        name = _check_name(raw["name"], errors)
        if name is not None:
            values["name"] = name
    if "edition" in raw:
        edition = clean_edition(raw["edition"], errors)
        if edition is not None:
            values["edition"] = edition
            if sub is not None:
                _coverage_errors(sub.character_class, edition, errors, list(sub.features.all()))
    if sub is not None and ("name" in values or "edition" in values) and "name" not in errors:
        new_name = values.get("name", sub.name)
        new_edition = values.get("edition", sub.edition)
        row = _clash(sub.character_class_id, new_name, new_edition, sub.pk)
        if row is not None and "edition" not in errors:
            errors["name"] = _taken_message(new_name, row.edition)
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

    if "spell_list_class_id" in raw:
        class_id = sub.character_class_id if sub else None
        _check_spell_list_class(club, class_id, raw["spell_list_class_id"], errors)
        values["spell_list_class_id"] = raw["spell_list_class_id"]
    if not errors and sub is not None:
        current = subclass_fields(sub)
        current["spell_list_class_id"] = sub.spell_list_class_id or 0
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
        if key == "spell_list_class_id" and key in values:
            sub.spell_list_class_id = values[key] or None
            fields.append("spell_list_class")
        elif values.get(key) is not None:
            setattr(sub, key, values[key])
            fields.append(key)
    if note_srd_edit(sub):
        fields.append("srd_edited")
    if fields:
        sub.save(update_fields=fields)


def apply_update(change, actor):
    payload = change.effective_payload
    sub = find_subclass(change.club, payload["subclass_id"], for_update=True)
    if sub is None:
        raise ChangeInvalid(f"No subclass with id {payload['subclass_id']}.")
    if not state_matches(subclass_fields(sub), change.before):
        raise ChangeInvalid(CHANGED_MESSAGE)
    edition = payload.get("edition", sub.edition)
    if "edition" in payload:
        errors = {}
        _coverage_errors(sub.character_class, edition, errors, list(sub.features.all()))
        if errors:
            raise ChangeInvalid(errors["edition"], errors=errors)
    if "name" in payload or "edition" in payload:
        _raise_if_taken(sub.character_class_id, payload.get("name", sub.name), edition, sub.pk)
    if "spell_list_class_id" in payload:
        errors = {}
        _check_spell_list_class(
            change.club, sub.character_class_id, payload["spell_list_class_id"], errors
        )
        if errors:
            _fail(errors)
    _save_fields(sub, payload)
    change.applied = subclass_fields(sub)
    change.target = sub
    return sub


def undo_update(change, actor) -> None:
    from ..models import ProposedChange

    if change.status != ProposedChange.Status.APPROVED:
        raise ChangeNotUndoable("Only approved changes can be undone")
    sub = find_subclass(change.club, change.effective_payload["subclass_id"], for_update=True)
    if sub is None:
        raise ChangeNotUndoable("The subclass no longer exists")
    if not state_matches(subclass_fields(sub), change.applied):
        raise ChangeNotUndoable("The subclass was edited after it was approved")
    before = change.before
    old_edition = before.get("edition", sub.edition)
    clash = _clash(sub.character_class_id, before["name"], old_edition, sub.pk)
    if clash is not None:
        message = _taken_message(before["name"], clash.edition)
        raise ChangeNotUndoable(f"The old name is now taken. {message}")
    if "edition" in before:
        errors = {}
        _coverage_errors(sub.character_class, old_edition, errors, list(sub.features.all()))
        if errors:
            raise ChangeNotUndoable(errors["edition"])
    if before.get("spell_list_class_id"):
        errors = {}
        _check_spell_list_class(
            change.club, sub.character_class_id, before["spell_list_class_id"], errors
        )
        if errors:
            raise ChangeNotUndoable(errors["spell_list_class_id"])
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
    if "edition" in payload:
        old = before.get("edition")
        rows.append(
            DiffRow(
                "Edition",
                edition_label(old) if "edition" in before else "—",
                edition_label(payload["edition"]),
            )
        )
    if "spell_list_class_id" in payload:
        rows.append(
            DiffRow(
                "Spell list",
                _spell_list_text(change.club, before.get("spell_list_class_id")),
                _spell_list_text(change.club, payload["spell_list_class_id"]),
            )
        )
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


def _pending_entry(kind, payload, club):
    """Return (class_id, lowercase name, edition, subclass_id) of a pending change, or None."""
    if kind == KIND_CREATE:
        if not isinstance(payload.get("name"), str):
            return None
        return (
            payload.get("class_id"),
            payload["name"].strip().lower(),
            payload.get("edition", BOTH),
            None,
        )
    if "name" not in payload and "edition" not in payload:
        return None
    sub = find_subclass(club, payload.get("subclass_id"))
    if sub is None:
        return None
    name = payload.get("name", sub.name)
    return sub.character_class_id, name.strip().lower(), payload.get("edition", sub.edition), sub.pk


def pending_clash(club, cleaned, exclude_ids) -> dict:
    """Refuse a subclass name that another pending proposal adds in a clashing edition."""
    kind = KIND_UPDATE if "subclass_id" in cleaned else KIND_CREATE
    ours = _pending_entry(kind, cleaned, club)
    if ours is None:
        return {}
    class_id, name, edition, sub_id = ours
    for _pk, other_kind, payload in pending_payloads(club, (KIND_CREATE, KIND_UPDATE), exclude_ids):
        other = _pending_entry(other_kind, payload, club)
        if other is None:
            continue
        o_class, o_name, o_edition, o_sub = other
        if sub_id is not None and o_sub == sub_id:
            continue
        if o_class != class_id or o_name != name:
            continue
        if BOTH in (edition, o_edition) or edition == o_edition:
            label = edition_label(o_edition)
            label = label.lower() if o_edition == BOTH else label
            return {
                "name": (
                    f"A pending proposal already adds a subclass named {name} in this class "
                    f"for {label}."
                )
            }
    return {}


def warnings(change) -> list[str]:
    """Warn when a pending edition change hides a subclass from characters who picked it."""
    from ..models import ProposedChange

    payload = change.effective_payload or {}
    if change.status != ProposedChange.Status.PENDING or "edition" not in payload:
        return []
    sub = find_subclass(change.club, payload.get("subclass_id"))
    new = payload["edition"]
    if sub is None or new == BOTH:
        return []
    count = hidden_pick_count(sub, new)
    if count <= 0:
        return []
    other = "2014" if new == "2024" else "2024"
    who = "1 character" if count == 1 else f"{count} characters"
    return [
        f"{who} on {other} rules picked this. They keep it, "
        f"but new {other} characters will not see it."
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
        pending_clash=pending_clash,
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
        pending_clash=pending_clash,
        warnings=warnings,
    )
)
