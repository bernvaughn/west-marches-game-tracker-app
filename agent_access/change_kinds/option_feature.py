"""The option_feature_create and option_feature_update change kinds (A79).

They add and edit features of species, classes, subclasses and backgrounds,
with the options of an option choice. They follow the same rules as the club
admin pages through ``character_options.rules.validate_feature``. Nothing is
ever deleted on apply: an option left out of an update is archived. Only a club
admin's connection may propose them.
"""

from django.core.exceptions import ValidationError

from character_options.editions import BOTH, clash_q, covers, edition_label
from character_options.srd_edits import note_srd_edit
from items.weapons import WEAPON_CATEGORIES

from . import register
from .base import ChangeInvalid, ChangeKind, ChangeNotUndoable, DiffRow, fmt_value
from .edition_names import (
    clash_message,
    clean_edition,
    hidden_pick_count,
    pending_payloads,
    state_matches,
)

KIND_CREATE = "option_feature_create"
LABEL_CREATE = "Add feature"
KIND_UPDATE = "option_feature_update"
LABEL_UPDATE = "Update feature"

SOURCE_TYPES = {
    "species": ("Species", "species", "Species"),
    "classes": ("CharacterClass", "character_class", "Class"),
    "subclasses": ("Subclass", "subclass", "Subclass"),
    "backgrounds": ("Background", "background", "Background"),
}
MAX_FEATURE_SPELLS = 40
MAX_SORT = 2147483647
CHANGED_MESSAGE = "This feature changed since it was proposed. Open it again and re-propose."
FEATURE_KEYS = (
    "name",
    "level",
    "description",
    "sort_order",
    "is_active",
    "grants_skills",
    "grants_saves",
    "grants_tools",
    "choice_kind",
    "choice_count",
    "choice_count_kind",
    "choice_from",
    "class_role",
    "uses_kind",
    "uses_count",
    "uses_ability",
    "recharge",
    "recharge_dice",
    "level_table",
    "restore_with",
    "resource",
    "formulas",
    "edition",
    "state_name",
    "choice_timing",
    "effects",
    "options",
    "spells",
)
_NUMBER_KEYS = (
    "uses_kind",
    "uses_count",
    "uses_ability",
    "recharge",
    "recharge_dice",
    "level_table",
)
_LIST_KEYS = ("grants_skills", "grants_saves", "grants_tools", "choice_from")
_SCALAR_KEYS = tuple(k for k in FEATURE_KEYS if k not in ("options", "spells"))


def number_defaults() -> dict:
    """The model defaults of the six number fields, with a fresh table dict."""
    return {
        "uses_kind": "",
        "uses_count": 0,
        "uses_ability": "",
        "recharge": "",
        "recharge_dice": "",
        "level_table": {},
    }


def _fail(errors):
    raise ChangeInvalid(next(iter(errors.values())), errors=errors)


def _model(source_type):
    from character_options import models

    return getattr(models, SOURCE_TYPES[source_type][0])


def _is_whole(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _source_type_of(feature) -> str:
    for slug, (_model_name, field, _label) in SOURCE_TYPES.items():
        if getattr(feature, f"{field}_id"):
            return slug
    return ""


def option_rows(feature) -> list[dict]:
    return [
        {
            "option_id": o.pk,
            "name": o.name,
            "description": o.description,
            "sort_order": o.sort_order,
            "is_active": o.is_active,
            "effects": list(o.effects or []),
        }
        for o in feature.options.order_by("pk")
    ]


def _spell_rows(feature) -> list[dict]:
    # Spell names can change without changing the grant snapshot.
    rows = [
        {
            "spell_id": g.spell_id,
            "level": g.level,
            "always_prepared": g.always_prepared,
            "option": g.option.name if g.option_id else None,
        }
        for g in feature.spell_grants.select_related("option")
    ]
    return sorted(rows, key=_spell_sort)


def _spell_sort(row):
    return ((row.get("option") or "").lower(), row["spell_id"])


def clean_spells(club, value, fields, source_type, errors, option_names=None) -> list[dict]:
    """Clean grant rows. `option_names` lists the feature's option names that a grant may name."""
    from character_options import rules
    from character_options.models import OptionFeature
    from spells.models import FeatureSpell, Spell

    if not isinstance(value, list):
        errors["spells"] = "Spells must be a list."
        return []
    if len(value) > MAX_FEATURE_SPELLS:
        errors["spells"] = f"A feature takes at most {MAX_FEATURE_SPELLS} grants."
        return []
    if value and source_type and source_type not in ("subclasses", "species"):
        errors["spells"] = "Only a subclass or species feature grants spells."
    names = {n.lower(): n for n in option_names or ()}

    feature_level = fields.get("level", 1)
    feature = OptionFeature(
        club=club,
        level=feature_level if _is_whole(feature_level) else rules.LEVEL_MIN,
        edition=fields.get("edition", BOTH),
    )
    ids = {
        row["spell_id"] for row in value if isinstance(row, dict) and _is_whole(row.get("spell_id"))
    }
    spells = Spell.objects.for_club(club).in_bulk(ids)
    seen = set()
    cleaned = []
    for i, row in enumerate(value):
        key = f"spells[{i}]"
        if not isinstance(row, dict):
            errors[key] = "A spell grant must be an object."
            continue
        for field in sorted(row.keys() - {"spell_id", "level", "always_prepared", "option"}):
            errors[f"{key}.{field}"] = f"Unknown grant field {field}."
        spell_id = row.get("spell_id")
        spell = None
        if not _is_whole(spell_id):
            errors[f"{key}.spell_id"] = "Spell id must be a whole number."
        else:
            spell = spells.get(spell_id)
            if spell is None:
                errors[f"{key}.spell_id"] = f"No spell with id {spell_id} in this club."
        option = row.get("option")
        if option is not None:
            if not isinstance(option, str) or option.lower() not in names:
                errors[f"{key}.option"] = f"No option named {option!r} on this feature."
                option = None
            else:
                option = names[option.lower()]
        if spell is not None:
            if (option, spell_id) in seen:
                where = "an option" if option else "a feature"
                errors[f"{key}.spell_id"] = f"{where.capitalize()} can grant a spell only once."
            seen.add((option, spell_id))

        level = row.get("level", feature_level)
        level_ok = _is_whole(level) and rules.LEVEL_MIN <= level <= rules.LEVEL_MAX
        if not level_ok:
            errors[f"{key}.level"] = f"Level must be {rules.LEVEL_MIN} to {rules.LEVEL_MAX}."
        always_prepared = row.get("always_prepared", True)
        if not isinstance(always_prepared, bool):
            errors[f"{key}.always_prepared"] = "Always prepared must be true or false."
        elif not always_prepared and source_type == "species":
            errors[f"{key}.always_prepared"] = "A species grant is always prepared."

        # The subclass can be unsaved. Its source type was checked above.
        grant = FeatureSpell(feature=feature, spell=spell, level=level if level_ok else None)
        try:
            grant.clean()
        except ValidationError as exc:
            for field, messages in exc.message_dict.items():
                if field != "feature":
                    field = "spell_id" if field == "spell" else field
                    errors.setdefault(f"{key}.{field}", messages[0])
        if spell is not None:
            cleaned.append(
                {
                    "spell_id": spell_id,
                    "level": level,
                    "always_prepared": always_prepared,
                    "option": option,
                }
            )
    return sorted(cleaned, key=_spell_sort)


def replace_spells(feature, rows) -> None:
    from spells.models import FeatureSpell

    """Replace every grant of the feature, option grants included. Options must exist."""
    feature.spell_grants.all().delete()
    options = {o.name.lower(): o for o in feature.options.all()}
    FeatureSpell.objects.bulk_create(
        [
            FeatureSpell(
                feature=feature,
                option=options[row["option"].lower()] if row.get("option") else None,
                spell_id=row["spell_id"],
                level=row["level"],
                always_prepared=row["always_prepared"],
            )
            for row in rows
        ]
    )


def spells_text(club, rows) -> str:
    from spells.models import Spell

    spells = Spell.objects.for_club(club).in_bulk(row["spell_id"] for row in rows)
    labels = []
    for row in rows:
        spell = spells.get(row["spell_id"])
        name = spell.name if spell else f"Spell {row['spell_id']}"
        status = "always prepared" if row["always_prepared"] else "on the list"
        label = f"{name} ({row['option']})" if row.get("option") else name
        labels.append(f"{label} (from {row['level']}, {status})")
    return ", ".join(labels) or "None"


def feature_fields(feature) -> dict:
    """The feature state used for `before`, `applied` and every stale check."""
    source_type = _source_type_of(feature)
    return {
        "source_type": source_type,
        "source_id": getattr(feature, f"{SOURCE_TYPES[source_type][1]}_id"),
        "feature_id": feature.pk,
        "name": feature.name,
        "level": feature.level,
        "description": feature.description,
        "sort_order": feature.sort_order,
        "is_active": feature.is_active,
        "grants_skills": list(feature.grants_skills or []),
        "grants_saves": list(feature.grants_saves or []),
        "grants_tools": list(feature.grants_tools or []),
        "choice_kind": feature.choice_kind,
        "choice_count": feature.choice_count,
        "choice_count_kind": feature.choice_count_kind,
        "choice_from": list(feature.choice_from or []),
        "class_role": feature.class_role,
        "uses_kind": feature.uses_kind,
        "uses_count": feature.uses_count,
        "uses_ability": feature.uses_ability,
        "recharge": feature.recharge,
        "recharge_dice": feature.recharge_dice,
        "level_table": dict(feature.level_table or {}),
        "restore_with": dict(feature.restore_with or {}),
        "resource": feature.resource,
        "formulas": list(feature.formulas or []),
        "edition": feature.edition,
        "state_name": feature.state_name,
        "choice_timing": feature.choice_timing,
        "effects": list(feature.effects or []),
        "options": option_rows(feature),
        "spells": _spell_rows(feature),
    }


def _state(d):
    """Supply defaults for fields absent from older feature snapshots."""
    return (
        {
            "class_role": "any",
            "grants_tools": [],
            "restore_with": {},
            "resource": "",
            "state_name": "",
            "choice_timing": "build",
            "choice_count_kind": "fixed",
            **number_defaults(),
            **d,
        }
        if d
        else d
    )


def _matches(current, stored) -> bool:
    """Like `state_matches`, but a stored state from before option effects or option grants
    ignores them."""
    if any("option" not in row for row in stored.get("spells") or []):
        current = {
            **current,
            "spells": [{k: v for k, v in r.items() if k != "option"} for r in current["spells"]],
        }
    stored_rows = stored.get("options") or []
    if any("effects" not in row for row in stored_rows):
        current = {
            **current,
            "options": [
                {k: v for k, v in row.items() if k != "effects"} for row in current["options"]
            ],
        }
    return state_matches(current, stored)


def find_feature(club, feature_id, *, for_update=False):
    from character_options.models import OptionFeature

    qs = OptionFeature.objects.for_club(club).filter(pk=feature_id)
    return (qs.select_for_update() if for_update else qs).first()


def _text(value) -> str:
    return value.strip() if isinstance(value, str) else ""


def _unknown(raw, allowed, errors):
    unknown = set(raw.keys()) - allowed
    if unknown:
        errors["unknown"] = f"Unknown fields: {', '.join(sorted(unknown))}"


def _check_extras(raw, errors):
    if "sort_order" in raw:
        value = raw["sort_order"]
        if not _is_whole(value) or not 0 <= value <= MAX_SORT:
            errors["sort_order"] = f"Sort order must be a whole number from 0 to {MAX_SORT}."
    if "is_active" in raw and not isinstance(raw["is_active"], bool):
        errors["is_active"] = "Active must be true or false."
    if "description" in raw and not isinstance(raw["description"], str):
        errors["description"] = "Description must be text."
    if "name" in raw and not isinstance(raw["name"], str):
        errors["name"] = "Name is required."
    if "class_role" in raw and not isinstance(raw["class_role"], str):
        errors["class_role"] = "Class role must be text."
    for key in (
        "choice_count_kind",
        "uses_kind",
        "uses_ability",
        "recharge",
        "recharge_dice",
        "resource",
        "state_name",
        "choice_timing",
    ):
        if key in raw and not isinstance(raw[key], str):
            errors[key] = f"{key.replace('_', ' ').capitalize()} must be text."
    if "uses_count" in raw and not _is_whole(raw["uses_count"]):
        errors["uses_count"] = "Uses count must be a whole number."
    if "level_table" in raw and not isinstance(raw["level_table"], dict):
        errors["level_table"] = "Level table must be an object with columns and rows."
    for key in (*_LIST_KEYS, "effects", "formulas"):
        if key in raw and not isinstance(raw[key], list):
            errors[key] = f"{key.capitalize()} must be a list."


def clean_options(value, errors, state_name="") -> list[dict] | None:
    """Return cleaned options, or None after adding errors under `options`.

    `state_name` is the feature's state name, which a while_on effect needs.
    """
    from character_options import effects, rules

    if not isinstance(value, list):
        errors["options"] = "Options must be a list of name and description."
        return None
    cleaned, seen, problems = [], set(), []
    for i, opt in enumerate(value, start=1):
        if not isinstance(opt, dict):
            problems.append(f"Option {i} must be an object with a name.")
            continue
        extra = set(opt) - {"name", "description", "effects"}
        if extra:
            problems.append(f"Option {i} has unknown fields: {', '.join(sorted(extra))}.")
        name = opt.get("name")
        desc = opt.get("description", "")
        name = name.strip() if isinstance(name, str) else ""
        if not name:
            problems.append(f"Option {i} needs a name.")
            continue
        if len(name) > rules.OPTION_NAME_MAX:
            problems.append(f"Option {i} name exceeds {rules.OPTION_NAME_MAX} characters.")
        if not isinstance(desc, str) or len(desc) > rules.OPTION_DESCRIPTION_MAX:
            problems.append(
                f"Option {i} description must be text of {rules.OPTION_DESCRIPTION_MAX} "
                "characters or fewer."
            )
            desc = ""
        if name.lower() in seen:
            problems.append(f"Option {i} repeats the name {name}.")
        seen.add(name.lower())
        item = {"name": name, "description": desc}
        if "effects" in opt:
            normalized = effects.normalize(opt["effects"])
            for message in effects.effect_errors(
                normalized, source_kind="option", state_name=state_name
            ):
                problems.append(f"Option {i}: {message}")
            item["effects"] = normalized
        cleaned.append(item)
    if problems:
        errors["options"] = " ".join(problems)
        return None
    return cleaned


def _check_options_against_choice(final, errors):
    """`final` holds the merged choice_kind, options (cleaned) and is_active."""
    options = final.get("options")
    if options is None:
        return
    kind = final.get("choice_kind") or ""
    if options and kind != "option":
        errors["options"] = "Options are only allowed when the choice kind is option."
    elif kind == "option" and not options:
        errors["options"] = "A choice of kind option needs at least one option."


def _normalise(raw_values) -> dict:
    """Fill defaults so `rules.validate_feature` sees complete fields."""
    from character_options import effects, rules

    out = dict(raw_values)
    if "effects" in out:
        out["effects"] = effects.normalize(out["effects"])
    if "formulas" in out:
        out["formulas"] = rules.normalize_formulas(out["formulas"])
    if isinstance(out.get("name"), str):
        out["name"] = out["name"].strip()
    if isinstance(out.get("state_name"), str):
        out["state_name"] = out["state_name"].strip()
    if isinstance(out.get("recharge_dice"), str):
        out["recharge_dice"] = rules.normalize_recharge_dice(out["recharge_dice"])
    return out


def _rule_errors(club, source, fields, errors, instance=None):
    from character_options import rules

    defaults = number_defaults()
    fields = {k: defaults[k] if k in errors and k in defaults else v for k, v in fields.items()}
    if source is None:
        found = rules.feature_field_errors(fields)
    else:
        found = rules.validate_feature(club, source, fields, instance=instance)
    for key, msg in found.items():
        errors.setdefault(key, msg)


def _label_of(source) -> str:
    for model_name, _field, label in SOURCE_TYPES.values():
        if type(source).__name__ == model_name:
            return label.lower()
    return "source"


def _edition_errors(source, source_edition, edition, errors):
    """Refuse a feature edition that the source does not cover."""
    if not covers(source_edition, edition):
        label = edition_label(source_edition)
        what = _label_of(source) if source is not None else "source"
        errors["edition"] = f"This {what} is for {label}. Its features must be for {label}."


def _name_clash(club, source, name, edition, instance=None):
    """Return the clash message for a feature name in the same edition, or None."""
    from character_options.models import OptionFeature

    if not isinstance(name, str) or not name.strip():
        return None
    field = next(f for m, f, _l in SOURCE_TYPES.values() if m == type(source).__name__)
    rows = OptionFeature.objects.for_club(club).filter(**{field: source})
    if instance is not None and instance.pk:
        rows = rows.exclude(pk=instance.pk)
    row = rows.filter(name__iexact=name.strip()).filter(clash_q(edition)).first()
    if row is None:
        return None
    return clash_message("feature", row.name, f"on this {_label_of(source)}", row.edition)


def _create_edition(payload, source=None) -> str:
    """The edition of a stored create: its own value, else the source's."""
    if "edition" in payload:
        return payload["edition"]
    if source is None:
        source = (
            _model(payload["source_type"]).objects.filter(pk=payload["source_id"]).first()
            if payload.get("source_type") in SOURCE_TYPES
            else None
        )
    return source.edition if source is not None else BOTH


def _clean_fields(club, source, raw, source_edition, errors, source_type):
    """Clean the feature fields of a create. Return fields; add every error to `errors`."""
    _check_extras(raw, errors)
    fields = {
        "name": "",
        "level": 1,
        "description": "",
        "is_active": True,
        "grants_skills": [],
        "grants_saves": [],
        "grants_tools": [],
        "choice_kind": "",
        "choice_count": 0,
        "choice_count_kind": "fixed",
        "choice_from": [],
        "class_role": "any",
        "effects": [],
        **number_defaults(),
        "restore_with": {},
        "resource": "",
        "state_name": "",
        "choice_timing": "build",
        "formulas": [],
    }
    fields.update({k: raw[k] for k in _SCALAR_KEYS if k in raw and k != "edition"})
    fields = _normalise(fields)
    edition = source_edition
    if "edition" in raw:
        parsed = clean_edition(raw["edition"], errors)
        edition = source_edition if parsed is None else parsed
    fields["edition"] = edition
    _edition_errors(source, source_edition, edition, errors)
    clash = None
    if source is not None and "name" not in errors:
        clash = _name_clash(club, source, fields["name"], edition)
    if not any(
        k in errors
        for k in (
            "name",
            "description",
            "class_role",
            "state_name",
            "choice_timing",
            "choice_count_kind",
            *_LIST_KEYS,
        )
    ):
        _rule_errors(club, source, fields, errors)
    if clash:
        errors["name"] = clash
    if source is None and "class_role" not in errors and source_type != "classes":
        if fields["class_role"] != "any":
            errors["class_role"] = "A class role is only on a class feature."
        if fields["choice_kind"] == "subclass":
            errors.setdefault("choice_kind", "A subclass choice is only on a class feature.")
    options = None
    if "options" in raw:
        options = clean_options(raw["options"], errors, _text(fields["state_name"]))
    elif fields["choice_kind"] == "option":
        errors.setdefault("options", "A choice of kind option needs at least one option.")
    if options is not None:
        _check_options_against_choice(
            {"choice_kind": fields.get("choice_kind"), "options": options}, errors
        )
    if options:
        fields["options"] = options
    if "spells" in raw:
        fields["spells"] = clean_spells(
            club, raw["spells"], fields, source_type, errors, [o["name"] for o in options or []]
        )
    return fields


def clean_nested_feature(club, source, raw, edition, *, source_type="subclasses") -> dict:
    """Clean one feature that a proposal nests under a source.

    `source` may be None when the source does not exist yet. `edition` is the
    source's edition. Raises ChangeInvalid with every field error. The result
    holds the feature fields and no source keys.
    """
    errors = {}
    if not isinstance(raw, dict):
        _fail({"feature": "A feature must be an object."})
    _unknown(raw, set(FEATURE_KEYS), errors)
    fields = _clean_fields(club, source, raw, edition, errors, source_type)
    if errors:
        _fail(errors)
    return fields


# --- create ---


def validate_create(club, raw: dict) -> dict:
    """Validate a create payload; collect every error and raise once."""
    errors = {}
    _unknown(raw, {"source_type", "source_id", *FEATURE_KEYS}, errors)
    source_type = raw.get("source_type")
    source = None
    if not isinstance(source_type, str) or source_type not in SOURCE_TYPES:
        errors["source_type"] = f"Source type must be one of: {', '.join(SOURCE_TYPES)}."
    else:
        source_id = raw.get("source_id")
        if not _is_whole(source_id):
            errors["source_id"] = "Source id must be a whole number."
        else:
            source = _model(source_type).objects.for_club(club).filter(pk=source_id).first()
            if source is None:
                label = SOURCE_TYPES[source_type][2].lower()
                errors["source_id"] = f"No {label} with id {source_id} in this club."

    fields = _clean_fields(
        club, source, raw, source.edition if source else BOTH, errors, source_type
    )
    if errors:
        _fail(errors)
    return {"source_type": source_type, "source_id": raw["source_id"], **fields}


def snapshot_create(club, cleaned: dict) -> dict:
    return {}


def _next_sort(source_type, source) -> int:
    from character_options.models import OptionFeature

    field = SOURCE_TYPES[source_type][1]
    last = OptionFeature.objects.filter(**{field: source}).order_by("-sort_order").first()
    return last.sort_order + 1 if last else 0


def _recheck(change, source, fields, instance=None):
    from character_options import rules

    errors = rules.validate_feature(change.club, source, fields, instance=instance)
    _edition_errors(source, source.edition, fields.get("edition", BOTH), errors)
    clash = _name_clash(
        change.club, source, fields.get("name"), fields.get("edition", BOTH), instance
    )
    if clash:
        errors["name"] = clash
    if errors:
        _fail(errors)


def apply_create(change, actor):
    from django.db import transaction

    from character_options.models import FeatureOption, OptionFeature

    payload = change.effective_payload
    source_type = payload["source_type"]
    source = _model(source_type).objects.for_club(change.club).filter(pk=payload["source_id"])
    source = source.first()
    if source is None:
        msg = f"No {SOURCE_TYPES[source_type][2].lower()} with id {payload['source_id']}."
        raise ChangeInvalid(msg, errors={"source_id": msg})
    fields = {k: payload[k] for k in _SCALAR_KEYS if k in payload}
    fields["edition"] = _create_edition(payload, source)
    _recheck(change, source, fields)
    errors = {}
    spells = clean_spells(
        change.club,
        payload.get("spells", []),
        fields,
        source_type,
        errors,
        [o["name"] for o in payload.get("options") or []],
    )
    if errors:
        _fail(errors)
    sort_order = payload.get("sort_order")
    if sort_order is None:
        sort_order = _next_sort(source_type, source)
    with transaction.atomic():
        feature = OptionFeature.objects.create(
            club=change.club,
            **{SOURCE_TYPES[source_type][1]: source},
            **{k: v for k, v in fields.items() if k != "sort_order"},
            sort_order=sort_order,
        )
        for i, opt in enumerate(payload.get("options") or []):
            FeatureOption.objects.create(
                feature=feature,
                name=opt["name"],
                description=opt["description"],
                effects=opt.get("effects", []),
                sort_order=i,
            )
        if spells:
            replace_spells(feature, spells)
    change.applied = feature_fields(feature)
    change.target = feature
    return feature


def _pick_message(obj, what):
    from character_options.services import pick_usage

    picks, history = pick_usage(obj)
    if picks or history:
        return f"{what} has recorded picks"
    return None


def undo_create(change, actor) -> None:
    from ..models import ProposedChange

    if change.status != ProposedChange.Status.APPROVED:
        raise ChangeNotUndoable("Only approved changes can be undone")
    feature = find_feature(change.club, (change.applied or {}).get("feature_id"))
    if feature is None:
        raise ChangeNotUndoable("The feature no longer exists")
    if not _matches(feature_fields(feature), _state(change.applied)):
        raise ChangeNotUndoable("The feature was edited after it was added")
    blocked = _pick_message(feature, "The feature")
    if blocked:
        raise ChangeNotUndoable(blocked)
    for option in feature.options.all():
        blocked = _pick_message(option, f"The option {option.name}")
        if blocked:
            raise ChangeNotUndoable(blocked)
    feature.delete()


# --- diff helpers ---


def _role_text(role) -> str:
    from character_options import rules

    return dict(rules.CLASS_ROLES).get(role or "any", str(role))


def _yes_no(value) -> str:
    return "Yes" if value else "No"


def _skills_text(keys) -> str:
    from character_options import rules

    return ", ".join(rules.skill_label(k) for k in keys) if keys else "None"


def _saves_text(keys) -> str:
    from character_options import rules

    labels = dict(rules.SAVES)
    return ", ".join(labels.get(k, k) for k in keys) if keys else "None"


def _tools_text(keys) -> str:
    from character_options import rules

    return ", ".join(rules.tool_label(k) for k in keys) if keys else "None"


def _choice_text(kind, count, choice_from, count_kind) -> str:
    from character_options import rules

    if not kind:
        return "No choice"
    if kind == "subclass":
        return "Pick 1 subclass"
    noun = {
        "skill": "skill",
        "expertise": "expertise",
        "feat": "feat",
        "tool": "tool",
        "skill_tool": "skill or tool",
        "mastery": "weapon mastery",
    }.get(kind, kind)
    if count_kind == "table" or count != 1:
        noun = "weapon masteries" if kind == "mastery" else f"{noun}s"
    categories = {"feat": rules.FEAT_CATEGORIES, "mastery": WEAPON_CATEGORIES}
    if kind in categories:
        labels = dict(categories[kind])
        listed = ", ".join(labels.get(k, k) for k in choice_from)
    else:
        listed = ", ".join(rules.choice_key_label(k) for k in choice_from)
    if count_kind == "table":
        text = f"Pick {noun} from the level table"
        return f"{text} ({listed})" if listed else text
    text = f"Pick {count} {noun}"
    if kind == "option":
        return text
    return f"{text} from {listed}" if listed else f"{text} (any)"


def _source_text(state) -> str:
    label = SOURCE_TYPES[state["source_type"]][2]
    source = _model(state["source_type"]).objects.filter(pk=state["source_id"]).first()
    return f"{label}: {source.name}" if source else f"{label} {state['source_id']}"


def _options_names(options) -> str:
    return ", ".join(o["name"] for o in options) if options else "None"


def _options_change(before_rows, new_list) -> str:
    old = {o["name"].lower(): o for o in before_rows}
    new = {o["name"].lower(): o for o in new_list}
    added = [o["name"] for k, o in new.items() if k not in old]
    archived = [o["name"] for k, o in old.items() if k not in new and o["is_active"]]
    changed = [
        o["name"]
        for k, o in new.items()
        if k in old and (old[k]["description"] != o["description"] or not old[k]["is_active"])
    ]
    parts = [
        f"{label}: {', '.join(names) if names else 'none'}."
        for label, names in (("Added", added), ("Archived", archived), ("Changed", changed))
    ]
    return " ".join(parts)


def _effects_text(items) -> str:
    from character_options import effects

    if not items:
        return "None"
    return "; ".join(effects.describe(e) for e in items)


def _option_effects_text(options) -> str:
    parts = [f"{o['name']}: {_effects_text(o.get('effects'))}" for o in options]
    return "; ".join(parts) or "None"


def _uses_text(values) -> str:
    from types import SimpleNamespace

    from character_options import feature_numbers

    defaults = number_defaults()
    merged = {k: values.get(k, defaults[k]) for k in _NUMBER_KEYS}
    merged["restore_with"] = values.get("restore_with", {})
    merged["resource"] = values.get("resource", "")
    return feature_numbers.uses_summary(SimpleNamespace(**merged)) or "None"


def _timing_text(key) -> str:
    from character_options import rules

    return dict(rules.CHOICE_TIMINGS).get(key, str(key))


def _table_text(table) -> str:
    from character_options import feature_numbers

    return feature_numbers.table_summary(table or {}) or "None"


def _number_rows(before, p) -> list[DiffRow]:
    """Number rows for review. `before` is empty on create."""
    from character_options import feature_numbers

    rows = []
    old_uses = _uses_text(before) if before else "—"
    old_table = _table_text(before.get("level_table")) if before else "—"
    after = {**(before or {}), **p}
    uses_keys = (
        "uses_kind",
        "uses_count",
        "uses_ability",
        "recharge",
        "recharge_dice",
        "restore_with",
        "resource",
    )
    if any(k in p for k in uses_keys) or not before:
        rows.append(DiffRow("Uses", old_uses, _uses_text(after)))
    if "level_table" in p or not before:
        rows.append(DiffRow("Level table", old_table, _table_text(after.get("level_table"))))
    if "formulas" in p or not before:
        old_formulas = feature_numbers.formulas_summary(before.get("formulas") or []) or "None"
        new_formulas = feature_numbers.formulas_summary(p.get("formulas") or []) or "None"
        rows.append(DiffRow("Formulas", old_formulas if before else "—", new_formulas))
    return rows


def diff_create(change) -> list[DiffRow]:
    p = change.effective_payload or {}
    sort_order = p.get("sort_order")
    rows = [
        DiffRow("Source", "—", _source_text(p)),
        DiffRow("Name", "—", fmt_value(p.get("name"))),
        DiffRow("Level", "—", str(p.get("level"))),
        DiffRow("Edition", "—", edition_label(_create_edition(p))),
        DiffRow("Class role", "—", _role_text(p.get("class_role"))),
        DiffRow("Description", "—", fmt_value(p.get("description"))),
        DiffRow("Sort order", "—", "End of list" if sort_order is None else str(sort_order)),
        DiffRow("Active", "—", _yes_no(p.get("is_active", True))),
        DiffRow("Skill proficiencies", "—", _skills_text(p.get("grants_skills"))),
        DiffRow("Saving throws", "—", _saves_text(p.get("grants_saves"))),
        DiffRow("Tool proficiencies", "—", _tools_text(p.get("grants_tools"))),
        DiffRow(
            "Choice",
            "—",
            _choice_text(
                p.get("choice_kind"),
                p.get("choice_count", 0),
                p.get("choice_from") or [],
                p.get("choice_count_kind"),
            ),
        ),
    ]
    if "spells" in p:
        rows.append(DiffRow("Spells", "—", spells_text(change.club, p["spells"])))
    rows.extend(_number_rows({}, p))
    rows.append(DiffRow("State name", "—", fmt_value(p.get("state_name", ""))))
    rows.append(DiffRow("Choice timing", "—", _timing_text(p.get("choice_timing", "build"))))
    rows.append(DiffRow("Effects", "—", _effects_text(p.get("effects"))))
    if p.get("options"):
        rows.append(DiffRow("Options", "—", _options_names(p["options"])))
        if any(o.get("effects") for o in p["options"]):
            rows.append(DiffRow("Option effects", "—", _option_effects_text(p["options"])))
    return rows


# --- update ---


def validate_update(club, raw: dict) -> dict:
    """Validate an update payload; collect every error and raise once."""
    errors = {}
    _unknown(raw, {"feature_id", *FEATURE_KEYS}, errors)
    feature_id = raw.get("feature_id")
    feature = None
    if not _is_whole(feature_id):
        errors["feature_id"] = "Feature id must be a whole number."
    else:
        feature = find_feature(club, feature_id)
        if feature is None:
            errors["feature_id"] = f"No feature with id {feature_id} in this club."
    sent = [k for k in FEATURE_KEYS if k in raw]
    if not sent:
        errors["fields"] = "Give at least one field to change."
    _check_extras(raw, errors)
    options = None
    if "options" in raw:
        if isinstance(raw.get("state_name"), str):
            state_name = raw["state_name"].strip()
        else:
            state_name = feature.state_name if feature is not None else ""
        options = clean_options(raw["options"], errors, state_name)
    edition = None
    if "edition" in raw:
        edition = clean_edition(raw["edition"], errors)
    if feature is not None:
        current = feature_fields(feature)
        merged = {k: current[k] for k in _SCALAR_KEYS}
        merged.update({k: raw[k] for k in _SCALAR_KEYS if k in raw and k != "edition"})
        if edition is not None:
            merged["edition"] = edition
            _edition_errors(feature.source, feature.source.edition, edition, errors)
        merged = _normalise(merged)
        clash = None
        if ("name" in raw or edition is not None) and "name" not in errors:
            clash = _name_clash(club, feature.source, merged["name"], merged["edition"], feature)
        if not any(
            k in errors
            for k in (
                "name",
                "description",
                "class_role",
                "state_name",
                "choice_timing",
                "choice_count_kind",
                *_LIST_KEYS,
            )
        ):
            _rule_errors(club, feature.source, merged, errors, instance=feature)
        if clash:
            errors["name"] = clash
        final_options = options
        if final_options is None and "options" not in raw:
            final_options = [o for o in current["options"] if o["is_active"]]
            if merged.get("choice_kind") == "option" and "choice_kind" in raw:
                if not final_options:
                    errors.setdefault(
                        "options", "A choice of kind option needs at least one option."
                    )
                final_options = None
        if final_options is not None:
            _check_options_against_choice(
                {"choice_kind": merged.get("choice_kind"), "options": final_options}, errors
            )
    spells = []
    if feature is not None:
        spells = _update_spells(club, raw, current, merged, errors, options)
    elif "spells" in raw:
        clean_spells(club, raw["spells"], {}, None, errors)
    if not errors and feature is not None:
        same = all(current[k] == merged[k] for k in sent if k in _SCALAR_KEYS)
        if "spells" in raw:
            same = same and current["spells"] == spells
        if "options" in raw:
            same = same and _options_same(current["options"], options)
        if same:
            errors["fields"] = "Nothing would change."
    if errors:
        _fail(errors)
    cleaned = {"feature_id": feature_id}
    for k in sent:
        if k == "options":
            cleaned[k] = options
        elif k == "spells":
            cleaned[k] = spells
        elif k == "name":
            cleaned[k] = merged["name"]
        elif k in ("edition", "effects", "formulas", "state_name", "recharge_dice"):
            cleaned[k] = merged[k]
        else:
            cleaned[k] = raw[k]
    return cleaned


def _update_spells(club, payload, current, merged, errors, new_options=None):
    """`new_options` is the cleaned option list of the same proposal, or None if not sent."""
    if "spells" not in payload and not {"level", "edition"}.intersection(payload):
        return current["spells"]
    before_error_count = len(errors)
    if new_options is None:
        new_options = [o for o in current["options"] if o["is_active"]]
    rows = clean_spells(
        club,
        payload.get("spells", current["spells"]),
        merged,
        current["source_type"],
        errors,
        [o["name"] for o in new_options],
    )
    if "spells" not in payload and len(errors) > before_error_count:
        errors["spells"] = (
            "Send a replacement list compatible with the new feature level and edition."
        )
    return rows


def _options_same(current_rows, new_list) -> bool:
    active = [o for o in current_rows if o["is_active"]]
    if len(active) != len(current_rows) or len(active) != len(new_list):
        return False
    for i, (old, new) in enumerate(
        zip(sorted(active, key=lambda o: o["sort_order"]), new_list, strict=True)
    ):
        if (old["name"], old["description"], old["sort_order"]) != (
            new["name"],
            new["description"],
            i,
        ):
            return False
        if "effects" in new and list(old.get("effects") or []) != new["effects"]:
            return False
    return True


def snapshot_update(club, cleaned: dict) -> dict:
    feature = find_feature(club, cleaned["feature_id"])
    return feature_fields(feature) if feature else {}


def _sync_options(feature, new_list) -> None:
    from character_options.models import FeatureOption

    existing = {o.name.lower(): o for o in feature.options.all()}
    keep = set()
    for i, opt in enumerate(new_list):
        key = opt["name"].lower()
        obj = existing.get(key)
        if obj is None:
            FeatureOption.objects.create(
                feature=feature,
                name=opt["name"],
                description=opt["description"],
                effects=opt.get("effects", []),
                sort_order=i,
            )
        else:
            obj.description = opt["description"]
            obj.sort_order = i
            obj.is_active = True
            fields = ["description", "sort_order", "is_active"]
            if "effects" in opt:
                obj.effects = opt["effects"]
                fields.append("effects")
            obj.save(update_fields=fields)
        keep.add(key)
    for key, obj in existing.items():
        if key not in keep and obj.is_active:
            obj.is_active = False
            obj.save(update_fields=["is_active"])


def apply_update(change, actor):
    from django.db import transaction

    payload = change.effective_payload
    feature = find_feature(change.club, payload["feature_id"], for_update=True)
    if feature is None:
        raise ChangeInvalid(f"No feature with id {payload['feature_id']}.")
    current = feature_fields(feature)
    if not _matches(current, _state(change.before)):
        raise ChangeInvalid(CHANGED_MESSAGE)
    merged = {k: current[k] for k in _SCALAR_KEYS}
    merged.update({k: payload[k] for k in _SCALAR_KEYS if k in payload})
    _recheck(change, feature.source, merged, instance=feature)
    errors = {}
    spells = _update_spells(change.club, payload, current, merged, errors, payload.get("options"))
    if errors:
        _fail(errors)
    with transaction.atomic():
        for k in _SCALAR_KEYS:
            if k in payload:
                setattr(feature, k, payload[k])
        note_srd_edit(feature)
        feature.save()
        if "options" in payload:
            _sync_options(feature, payload["options"])
        if "spells" in payload:
            replace_spells(feature, spells)
    feature = find_feature(change.club, feature.pk)
    change.applied = feature_fields(feature)
    change.target = feature
    return feature


def undo_update(change, actor) -> None:
    from django.db import transaction

    from ..models import ProposedChange

    if change.status != ProposedChange.Status.APPROVED:
        raise ChangeNotUndoable("Only approved changes can be undone")
    feature = find_feature(change.club, change.effective_payload["feature_id"], for_update=True)
    if feature is None:
        raise ChangeNotUndoable("The feature no longer exists")
    if not _matches(feature_fields(feature), _state(change.applied)):
        raise ChangeNotUndoable("The feature was edited after it was approved")
    before = _state(change.before)
    old_ids = {o["option_id"] for o in before["options"]}
    created = [o for o in feature.options.all() if o.pk not in old_ids]
    for option in created:
        blocked = _pick_message(option, f"The option {option.name}")
        if blocked:
            raise ChangeNotUndoable(f"{blocked}, so the change cannot be undone")
    from character_options import rules

    merged = {k: getattr(feature, k) for k in _SCALAR_KEYS}
    merged.update({k: before[k] for k in _SCALAR_KEYS if k in before})
    errors = rules.validate_feature(change.club, feature.source, merged, instance=feature)
    _edition_errors(feature.source, feature.source.edition, merged["edition"], errors)
    clash = _name_clash(change.club, feature.source, merged["name"], merged["edition"], feature)
    if clash:
        errors["name"] = clash
    restore_spells = "spells" in change.effective_payload and "spells" in before
    if restore_spells or {"level", "edition"}.intersection(change.effective_payload):
        clean_spells(
            change.club,
            before["spells"] if restore_spells else _spell_rows(feature),
            merged,
            _source_type_of(feature),
            errors,
            [o["name"] for o in before["options"]],
        )
    if errors:
        raise ChangeNotUndoable(f"The earlier state now clashes. {next(iter(errors.values()))}")
    with transaction.atomic():
        for k in _SCALAR_KEYS:
            if k in before:
                setattr(feature, k, before[k])
        feature.save()
        for option in created:
            option.delete()
        for old in before["options"]:
            restore = {
                "name": old["name"],
                "description": old["description"],
                "sort_order": old["sort_order"],
                "is_active": old["is_active"],
            }
            if "effects" in old:
                restore["effects"] = old["effects"]
            feature.options.filter(pk=old["option_id"]).update(**restore)
        if restore_spells:
            replace_spells(feature, before["spells"])


def diff_update(change) -> list[DiffRow]:
    p = change.effective_payload or {}
    b = _state(change.before or {})
    rows = [
        DiffRow("Source", _source_text(b), _source_text(b)),
        DiffRow("Name", fmt_value(b.get("name")), fmt_value(p.get("name", b.get("name")))),
    ]
    if "level" in p:
        rows.append(DiffRow("Level", str(b.get("level")), str(p["level"])))
    if "spells" in p:
        rows.append(
            DiffRow(
                "Spells",
                spells_text(change.club, b.get("spells", [])),
                spells_text(change.club, p["spells"]),
            )
        )
    if "edition" in p:
        rows.append(
            DiffRow("Edition", edition_label(b.get("edition", "")), edition_label(p["edition"]))
        )
    if "class_role" in p:
        rows.append(
            DiffRow("Class role", _role_text(b.get("class_role")), _role_text(p["class_role"]))
        )
    if "description" in p:
        rows.append(
            DiffRow("Description", fmt_value(b.get("description")), fmt_value(p["description"]))
        )
    if "state_name" in p:
        rows.append(
            DiffRow("State name", fmt_value(b.get("state_name")), fmt_value(p["state_name"]))
        )
    if "choice_timing" in p:
        rows.append(
            DiffRow(
                "Choice timing",
                _timing_text(b.get("choice_timing")),
                _timing_text(p["choice_timing"]),
            )
        )
    if "sort_order" in p:
        rows.append(DiffRow("Sort order", str(b.get("sort_order")), str(p["sort_order"])))
    if "is_active" in p:
        rows.append(DiffRow("Active", _yes_no(b.get("is_active")), _yes_no(p["is_active"])))
    if "grants_skills" in p:
        rows.append(
            DiffRow(
                "Skill proficiencies",
                _skills_text(b.get("grants_skills")),
                _skills_text(p["grants_skills"]),
            )
        )
    if "grants_saves" in p:
        rows.append(
            DiffRow(
                "Saving throws", _saves_text(b.get("grants_saves")), _saves_text(p["grants_saves"])
            )
        )
    if "grants_tools" in p:
        rows.append(
            DiffRow(
                "Tool proficiencies",
                _tools_text(b.get("grants_tools")),
                _tools_text(p["grants_tools"]),
            )
        )
    if any(k in p for k in ("choice_kind", "choice_count", "choice_from", "choice_count_kind")):

        def pick(key):
            return p.get(key, b.get(key))

        rows.append(
            DiffRow(
                "Choice",
                _choice_text(
                    b.get("choice_kind"),
                    b.get("choice_count", 0),
                    b.get("choice_from") or [],
                    b.get("choice_count_kind"),
                ),
                _choice_text(
                    pick("choice_kind"),
                    pick("choice_count") or 0,
                    pick("choice_from") or [],
                    pick("choice_count_kind"),
                ),
            )
        )
    rows.extend(_number_rows(b, p))
    if "effects" in p:
        rows.append(
            DiffRow("Effects", _effects_text(b.get("effects")), _effects_text(p["effects"]))
        )
    if "options" in p:
        active = [o for o in b.get("options", []) if o["is_active"]]
        rows.append(
            DiffRow(
                "Options",
                _options_names(active),
                _options_change(b.get("options", []), p["options"]),
            )
        )
        with_effects = [o for o in p["options"] if "effects" in o]
        if with_effects:
            old = {o["name"].lower(): o for o in b.get("options", [])}
            before = [old[o["name"].lower()] for o in with_effects if o["name"].lower() in old]
            rows.append(
                DiffRow(
                    "Option effects",
                    _option_effects_text(before),
                    _option_effects_text(with_effects),
                )
            )
    return rows


def _source_key(payload) -> tuple | None:
    if payload.get("source_type") in SOURCE_TYPES and payload.get("source_id") is not None:
        return payload["source_type"], payload["source_id"]
    return None


def _pending_entry(kind, payload, club):
    """Return (source_key, lowercase name, edition, feature_id) of a pending change, or None."""
    if kind == KIND_CREATE:
        key = _source_key(payload)
        if key is None or not isinstance(payload.get("name"), str):
            return None
        return key, payload["name"].strip().lower(), _create_edition(payload), None
    if "name" not in payload and "edition" not in payload:
        return None
    feature = find_feature(club, payload.get("feature_id"))
    if feature is None:
        return None
    name = payload.get("name", feature.name)
    edition = payload.get("edition", feature.edition)
    key = (_source_type_of(feature), feature.source.pk)
    return key, name.strip().lower(), edition, feature.pk


def pending_clash(club, cleaned, exclude_ids) -> dict:
    """Refuse a feature name that another pending proposal adds in a clashing edition."""
    kind = KIND_UPDATE if "feature_id" in cleaned else KIND_CREATE
    ours = _pending_entry(kind, cleaned, club)
    if ours is None:
        return {}
    key, name, edition, feature_id = ours
    for _pk, other_kind, payload in pending_payloads(club, (KIND_CREATE, KIND_UPDATE), exclude_ids):
        other = _pending_entry(other_kind, payload, club)
        if other is None:
            continue
        o_key, o_name, o_edition, o_feature = other
        if feature_id is not None and o_feature == feature_id:
            continue
        if o_key != key or o_name != name:
            continue
        if BOTH in (edition, o_edition) or edition == o_edition:
            label = edition_label(o_edition)
            label = label.lower() if o_edition == BOTH else label
            return {
                "name": (
                    f"A pending proposal already adds a feature named {name} on this "
                    f"{SOURCE_TYPES[key[0]][2].lower()} for {label}."
                )
            }
    return {}


def warnings(change) -> list[str]:
    """Warn when a pending edition change hides a feature from characters who picked it."""
    from ..models import ProposedChange

    payload = change.effective_payload or {}
    if change.status != ProposedChange.Status.PENDING or "edition" not in payload:
        return []
    feature = find_feature(change.club, payload.get("feature_id"))
    new = payload["edition"]
    if feature is None or new == BOTH:
        return []
    count = hidden_pick_count(feature, new)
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
