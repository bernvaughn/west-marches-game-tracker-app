"""The shop_create change kind."""

from django.core.exceptions import ValidationError
from django.db import transaction

from shops.models import MAX_DEPARTMENTS

from . import register
from .base import ChangeInvalid, ChangeKind, ChangeNotUndoable, DiffRow, validate_name
from .downtime_action import _date_iso, _parse_date

# The 11 form fields that validate accepts and returns
_SHOP_FIELDS = [
    "name",
    "description",
    "keeper_name",
    "keeper_description",
    "color",
    "silhouette",
    "building",
    "street_position",
    "symbol",
    "sell_percent",
    "buy_percent",
]

# Optional shorthand / extra fields. Not Shop fields; never passed to Shop.objects.create.
_DATE_FIELDS = ["start_date", "end_date"]
_EXTRA_FIELDS = ["departments"]

# Optional departments field: list of club item tag names (max 12, case-insensitive).
_DEPARTMENTS_FIELD = "departments"
_MAX_DEPARTMENTS = 12


def validate(club, raw: dict) -> dict:
    """Validate raw input and return a cleaned dict.

    - Rejects unknown keys (start_date/end_date/departments are allowed)
    - Fills omitted keys with Shop field defaults
    - Enforces name required and unique per club (case-insensitive)
    - Enforces text limits: name 200, description/keeper text 5000
    - Uses ShopForm for field-level validation (choices, 0-1000 percents)
    - Validates start_date/end_date: ISO format, end not before start,
      end_date requires start_date
    - Validates departments: list of club tag names, case-insensitive,
      max 12, no retired, no repeats, no unknown
    All collected errors are reported at once.
    """
    from items.models import ItemTag
    from shops.forms.manage import ShopForm
    from shops.models import Shop

    errors = {}

<<<<<<< HEAD
    # Reject unknown keys (date and department fields are allowed)
    known = set(_SHOP_FIELDS) | set(_DATE_FIELDS) | set(_EXTRA_FIELDS)
    unknown = set(raw.keys()) - known
    if unknown:
        raise ChangeInvalid(f"Unknown fields: {', '.join(sorted(unknown))}")

    # Validate departments if present
    departments_cleaned = None
    if _DEPARTMENTS_FIELD in raw:
        departments_raw = raw[_DEPARTMENTS_FIELD]
        if not isinstance(departments_raw, list):
            errors[_DEPARTMENTS_FIELD] = "departments must be a list of names."
        else:
            # Validate each element is a string
            for idx, name in enumerate(departments_raw):
                if not isinstance(name, str):
                    errors[_DEPARTMENTS_FIELD] = f"departments[{idx}] must be a name."
                    break
            if _DEPARTMENTS_FIELD not in errors:
                # Look up tags case-insensitively, trimmed
                tag_names = [n.strip() for n in departments_raw]
                # Check for empty names
                if any(n == "" for n in tag_names):
                    errors[_DEPARTMENTS_FIELD] = "departments must be a list of names."
                else:
                    # Fetch all club tags once
                    club_tags = {tag.name.lower(): tag for tag in ItemTag.objects.for_club(club)}
                    seen = set()
                    tags = []
                    for name in tag_names:
                        tag = club_tags.get(name.lower())
                        if tag is None:
                            errors[_DEPARTMENTS_FIELD] = (
                                f'Unknown department tag "{name}". Use a tag name from this club.'
                            )
                            break
                        if tag.retired:
                            errors[_DEPARTMENTS_FIELD] = f'Department tag "{name}" is retired.'
                            break
                        if tag.pk in seen:
                            # Use canonical tag name for error message
                            errors[_DEPARTMENTS_FIELD] = f'"{tag.name}" appears more than once.'
                            break
                        seen.add(tag.pk)
                        tags.append(tag)
                    if _DEPARTMENTS_FIELD not in errors:
                        if len(tags) > _MAX_DEPARTMENTS:
                            errors[_DEPARTMENTS_FIELD] = (
                                f"A shop can have at most {_MAX_DEPARTMENTS} departments."
                            )
                        elif tags:
                            departments_cleaned = [tag.name for tag in tags]
                        # Empty list: departments_cleaned stays None, so no key in result

    # Blank look values fall back to the model default (parchment / hooded_trader /
    # general_store) so an explicit blank means "use the default".
    data = dict(raw)
    for field in ("color", "silhouette", "building"):
        if data.get(field) in ("", None):
            data.pop(field, None)
    # Remove departments from data passed to ShopForm (not a Shop field)
    data.pop(_DEPARTMENTS_FIELD, None)

    # Start with model defaults for optional fields
    defaults = {}
    for field in _SHOP_FIELDS:
        model_field = Shop._meta.get_field(field)
        if model_field.has_default() or model_field.blank:
            defaults[field] = model_field.get_default() if model_field.has_default() else ""

    # Merge raw over defaults
    data = {**defaults, **data}

    # Strip name
    if "name" in data and isinstance(data["name"], str):
        data["name"] = data["name"].strip()

    # --- Date validation (start_date / end_date) ---
    start_raw = raw.get("start_date")
    end_raw = raw.get("end_date")
    start_date = None
    end_date = None
    if start_raw is not None:
        try:
            start_date = _parse_date(start_raw)
        except ValueError:
            errors["start_date"] = "start_date must be an ISO date (YYYY-MM-DD)"
            start_date = None
    if end_raw is not None:
        try:
            end_date = _parse_date(end_raw)
        except ValueError:
            errors["end_date"] = "end_date must be an ISO date (YYYY-MM-DD)"
            end_date = None
    if end_raw is not None and start_raw is None:
        errors["end_date"] = "end_date needs a start_date"
    if start_date and end_date and start_date > end_date:
        errors["end_date"] = "end_date must not be before start_date"

    # --- Departments validation (departments) ---
    # Kept out of _SHOP_FIELDS and ShopForm, like the date fields.
    cleaned_departments = None
    departments_raw = raw.get("departments")
    if departments_raw is not None:
        if not isinstance(departments_raw, list):
            errors["departments"] = "departments must be a list of names."
        else:
            bad_index = next(
                (i for i, value in enumerate(departments_raw) if not isinstance(value, str)),
                None,
            )
            if bad_index is not None:
                errors["departments"] = f"departments[{bad_index}] must be a name."
            elif len(departments_raw) > MAX_DEPARTMENTS:
                errors["departments"] = f"A shop can have at most {MAX_DEPARTMENTS} departments."
            else:
                from items.models import ItemTag
                from shops.departments import validate_department_tags

                resolved = []
                for name in departments_raw:
                    key = name.strip()
                    tag = ItemTag.objects.for_club(club).filter(name__iexact=key).first()
                    if tag is None:
                        errors["departments"] = (
                            f'Unknown department tag "{key}". Use a tag name from this club.'
                        )
                        break
                    if tag.retired:
                        errors["departments"] = f'Department tag "{key}" is retired.'
                        break
                    resolved.append(tag)
                if "departments" not in errors:
                    try:
                        validate_department_tags(club, resolved)
                    except ValidationError as exc:
                        errors["departments"] = (
                            exc.messages[0] if exc.messages else "Invalid departments."
                        )
                if "departments" not in errors:
                    cleaned_departments = [tag.name for tag in resolved]

    # Strip the date fields before ShopForm (they are not Shop fields)
    for field in _DATE_FIELDS:
        data.pop(field, None)

    # Bind form and validate
    form = ShopForm(data, club=club)
    if not form.is_valid():
        # Convert form errors to a flat dict. For the shop look fields, list the
        # valid choices so a bad value's error names every allowed value.
        valid_values = {
            "color": list(Shop.Color.values),
            "silhouette": list(Shop.Silhouette.values),
            "building": list(Shop.Building.values),
        }
        for field, messages in form.errors.items():
            message = messages[0] if messages else "Invalid"
            if field in valid_values:
                value = raw.get(field)
                message = (
                    f"'{value}' is not a valid {field}. "
                    f"Valid values: {', '.join(valid_values[field])}."
                )
            errors[field] = message

    cleaned = form.cleaned_data

    # Add departments to cleaned if valid and non-empty
    if departments_cleaned:
        cleaned[_DEPARTMENTS_FIELD] = departments_cleaned

    # Enforce text limits (model has max_length=200 for name, TextField for others)
    name = cleaned.get("name", "")
    if name:
        try:
            validate_name(name, field_name="name")
        except ChangeInvalid as exc:
            errors["name"] = exc.errors["name"]
    for field in ("description", "keeper_description"):
        value = cleaned.get(field, "")
        if len(value) > 5000:
            errors[field] = f"{field} exceeds 5000 characters"

    # Name clash check (case-insensitive)
    if Shop.objects.for_club(club).filter(name__iexact=name).exists():
        existing = Shop.objects.for_club(club).get(name__iexact=name)
        errors["name"] = f"Shop name already exists (id={existing.pk})"

    # Report every problem at once. Use the first error as the message so
    # callers that read str(exc) still see a specific problem.
    if errors:
        first_field, first_msg = next(iter(errors.items()))
        raise ChangeInvalid(f"{first_field}: {first_msg}", errors=errors)

    # Return the 11 form fields plus start_date/end_date/departments as ISO strings when given
    # Only include departments if it was in the raw input and is non-empty
    result = {k: cleaned[k] for k in _SHOP_FIELDS if k in cleaned}
<<<<<<< HEAD
    if cleaned_departments:
        result["departments"] = cleaned_departments
    if start_date is not None:
        result["start_date"] = _date_iso(start_date)
    if end_date is not None:
        result["end_date"] = _date_iso(end_date)
    return result


def snapshot(club, cleaned: dict) -> dict:
    """Snapshot before state. Empty for a new shop."""
    return {}


def _shop_fields(shop) -> dict:
    """Read the 11 shop fields back from the saved row (JSON safe)."""
    return {field: getattr(shop, field) for field in _SHOP_FIELDS}


def rotation_summary(payload) -> str:
    """Return a date summary fragment for a shop_create payload, or ''.

    Example: ", opens 2026-06-01, no close date"
    """
    start = payload.get("start_date")
    if not start:
        return ""
    end = payload.get("end_date")
    end_text = end if end else "no close date"
    return f", opens {start}, {end_text}"


def _department_tags(change, names) -> list:
    """Resolve department names to the club's tags, or raise ChangeInvalid.

    Re-checks at apply time: an unknown or retired tag refuses the change
    and leaves it pending, with no shop created.
    """
    from items.models import ItemTag

    if not names:
        return []
    tags = []
    for name in names:
        key = name.strip()
        tag = ItemTag.objects.for_club(change.club).filter(name__iexact=key).first()
        if tag is None:
            raise ChangeInvalid(
                f'Unknown department tag "{key}". Use a tag name from this club.',
                errors={
                    "departments": f'Unknown department tag "{key}". Use a tag name from this club.'
                },
            )
        if tag.retired:
            raise ChangeInvalid(
                f'Department tag "{key}" is retired.',
                errors={"departments": f'Department tag "{key}" is retired.'},
            )
        tags.append(tag)
    return tags


def apply(change, actor):
    """Create the Shop in the change's club, store `applied`, return the shop.

    Re-checks the name clash (case-insensitive) in the club. A clash raises
    ChangeInvalid and the service leaves the change pending.

    When start_date is set, also creates a one-shop Rotation named after the
    shop in the same transaction, and records rotation_id (plus its dates) in
    applied. The date fields are never passed to Shop.objects.create.

    If departments is in the payload, creates ShopDepartment rows via set_departments.
    Re-validates departments at apply time (retired check).
    """
    from shops.departments import set_departments
    from shops.models import Rotation, Shop

    fields = {k: change.effective_payload[k] for k in _SHOP_FIELDS}

    clash = Shop.objects.for_club(change.club).filter(name__iexact=fields["name"]).first()
    if clash is not None:
        raise ChangeInvalid(f"Shop name already exists (id={clash.pk})")

    # Re-resolve the department names before creating the shop: a tag may have
    # been retired or renamed since the proposal. A refusal leaves the change
    # pending with nothing created.
    tags = _department_tags(change, change.effective_payload.get("departments"))

    shop = Shop.objects.create(club=change.club, **fields)

    applied = _shop_fields(shop)
    if tags:
        from shops.departments import set_departments

        set_departments(shop, tags)
        applied["departments"] = [tag.name for tag in tags]
        applied["department_tag_ids"] = [tag.pk for tag in tags]

    start_raw = change.effective_payload.get("start_date")
    if start_raw:
        with transaction.atomic():
            rotation = Rotation.objects.create(
                club=change.club,
                name=shop.name,
                open_date=_parse_date(start_raw),
                close_date=_parse_date(change.effective_payload.get("end_date")),
            )
            rotation.shops.add(shop)
        applied["rotation_id"] = rotation.pk
        applied["rotation_open_date"] = _date_iso(rotation.open_date)
        applied["rotation_close_date"] = _date_iso(rotation.close_date)

    # Handle departments
    departments_names = change.effective_payload.get("departments")
    if departments_names is not None:
        from items.models import ItemTag

        club_tags = {tag.name.lower(): tag for tag in ItemTag.objects.for_club(change.club)}
        tags = []
        for n in departments_names:
            tag = club_tags.get(n.lower())
            if tag is None:
                raise ChangeInvalid(f'Unknown department tag "{n}". Use a tag name from this club.')
            if tag.retired:
                raise ChangeInvalid(f'Department tag "{n}" is retired.')
            tags.append(tag)
        set_departments(shop, tags)
        applied["departments"] = departments_names
        applied["department_tag_ids"] = [d.tag_id for d in shop.departments.order_by("position")]

    change.applied = applied
    return shop


def undo(change, actor) -> None:
    """Delete the shop if it is untouched; otherwise raise ChangeNotUndoable.

    Checks, in order: approved status, shop exists, not edited after apply,
    no stock, not in a rotation, not a favourite, no ledger history.

    When the shop was created with a one-shop rotation (applied holds
    rotation_id), undo removes that rotation first — but only if it is
    unchanged and holds just this shop. Otherwise it refuses like any other
    "shop is in a rotation" case. If the rotation is already gone, only the
    shop is deleted.

    Also checks that departments were not edited after apply.
    """
    from django.contrib.contenttypes.models import ContentType

    from ledger.models import LedgerEntry
    from shops.models import FavoriteShop, Rotation, Shop, ShopStock

    from ..models import ProposedChange

    # 1. Only approved changes can be undone (the service also guards this;
    #    keep the check for direct calls to the kind).
    if change.status != ProposedChange.Status.APPROVED:
        raise ChangeNotUndoable("Only approved changes can be undone")

    # 2. Lock the shop row; the service already holds a transaction.
    shop = (
        Shop.objects.for_club(change.club).select_for_update().filter(pk=change.target_id).first()
    )
    if shop is None:
        raise ChangeNotUndoable("The shop no longer exists")

    # 3. Refuse edits: live shop fields must match the shop fields apply stored.
    #    Compare only the 11 shop fields; extra keys (rotation_id, ...) must not
    #    trip "edited".
    applied_shop_fields = {k: change.applied.get(k) for k in _SHOP_FIELDS}
    if _shop_fields(shop) != applied_shop_fields:
        raise ChangeNotUndoable("The shop was edited after it was created")

<<<<<<< HEAD
    # Refuse if the departments were edited after creation (added, removed,
    # or reordered). Rows cascade-delete with the shop, so an untouched shop
    # needs no extra cleanup on undo.
    applied_tag_ids = change.applied.get("department_tag_ids") or []
    live_tag_ids = list(shop.departments.order_by("position").values_list("tag_id", flat=True))
    if applied_tag_ids != live_tag_ids:
        raise ChangeNotUndoable("The shop was edited after it was created")

    # 4. Refuse if the shop has stock.
    if ShopStock.objects.filter(shop=shop).exists():
        raise ChangeNotUndoable("The shop has stock")

    # 5. Rotation handling.
    own_id = change.applied.get("rotation_id")
    if shop.rotations.exists():
        if own_id is None:
            # Shop was added to a rotation after creation (not via our shorthand).
            raise ChangeNotUndoable("The shop is in a rotation")
        # Refuse if another rotation uses this shop.
        if shop.rotations.exclude(pk=own_id).exists():
            raise ChangeNotUndoable("The shop is in a rotation")
        # The own rotation, if it still exists, must be unchanged and hold just
        # this shop.
        own_rotation = Rotation.objects.for_club(change.club).filter(pk=own_id).first()
        if own_rotation is not None:
            if (
                own_rotation.shops.count() != 1
                or own_rotation.shops.first().pk != shop.pk
                or own_rotation.name != shop.name
                or _date_iso(own_rotation.open_date) != change.applied.get("rotation_open_date")
                or _date_iso(own_rotation.close_date) != change.applied.get("rotation_close_date")
            ):
                raise ChangeNotUndoable("The shop is in a rotation")
            own_rotation.delete()
        # If the rotation is already gone, nothing to remove.

    # 6. Refuse if the shop is a favourite.
    shop_ct = ContentType.objects.get_for_model(Shop)
    if FavoriteShop.objects.filter(content_type=shop_ct, object_id=shop.pk).exists():
        raise ChangeNotUndoable("The shop is a favourite")

    # 7. Refuse if the shop has ledger history (its FK is PROTECT; check first).
    if LedgerEntry.objects.filter(shop=shop).exists():
        raise ChangeNotUndoable("The shop has ledger history")

    shop.delete()


def diff(change) -> list[DiffRow]:
    """Return one DiffRow per field in fixed order, with choice labels.

    Appends rotation date rows when start_date is in the payload. With no dates
    there is one row telling the admin the shop will not show until a rotation
    holds it.

    Appends a Departments row when departments is in the payload.
    """
    from shops.models import Shop

    rows = []
    payload = change.effective_payload or {}

    # Build choice label maps
    color_labels = dict(Shop.Color.choices)
    silhouette_labels = dict(Shop.Silhouette.choices)
    building_labels = dict(Shop.Building.choices)

    field_order = [
        ("name", "Name", lambda v: v),
        ("description", "Description", lambda v: v),
        ("keeper_name", "Keeper name", lambda v: v),
        ("keeper_description", "Keeper description", lambda v: v),
        ("color", "Color", lambda v: color_labels.get(v, v)),
        ("silhouette", "Silhouette", lambda v: silhouette_labels.get(v, v)),
        ("building", "Building", lambda v: building_labels.get(v, v)),
        ("street_position", "Street position", lambda v: str(v)),
        ("symbol", "Symbol", lambda v: v),
        ("sell_percent", "Sell percent", lambda v: str(v)),
        ("buy_percent", "Buy percent", lambda v: str(v)),
    ]

    for field_key, label, fmt in field_order:
        after = payload.get(field_key, "")
        rows.append(DiffRow(label=label, before="", after=fmt(after)))

<<<<<<< HEAD
    # Departments row (only when the proposal carries the key)
    departments = payload.get("departments")
    if departments:
        rows.append(
            DiffRow(
                label="Departments",
                before="",
                after=", ".join(
                    f"{position}. {name}" for position, name in enumerate(departments, start=1)
                ),
            )
        )

    # Rotation date rows
    start = payload.get("start_date")
    if start:
        name = payload.get("name", "")
        rows.append(DiffRow(label="Rotation name", before="", after=name))
        rows.append(DiffRow(label="Opens", before="", after=start))
        end = payload.get("end_date")
        rows.append(DiffRow(label="Closes", before="", after=end if end else "no close date"))
    else:
        rows.append(
            DiffRow(
                label="Rotation",
                before="",
                after="None. The shop will not show until a rotation holds it.",
            )
        )

    return rows


shop_create = ChangeKind(
    key="shop_create",
    label="Create shop",
    feature="shops",
    validate=validate,
    snapshot=snapshot,
    apply=apply,
    undo=undo,
    diff=diff,
)

# Register this kind
register(shop_create)
