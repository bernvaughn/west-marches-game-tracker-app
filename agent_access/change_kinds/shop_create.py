"""The shop_create change kind."""

from . import register
from .base import ChangeInvalid, ChangeKind, DiffRow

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


def validate(club, raw: dict) -> dict:
    """Validate raw input and return a cleaned dict of the 11 shop fields.

    - Rejects unknown keys
    - Fills omitted keys with Shop field defaults
    - Enforces name required and unique per club (case-insensitive)
    - Enforces text limits: name 200, description/keeper text 5000
    - Uses ShopForm for field-level validation (choices, 0-1000 percents)
    """
    from shops.forms.manage import ShopForm
    from shops.models import Shop

    # Reject unknown keys
    unknown = set(raw.keys()) - set(_SHOP_FIELDS)
    if unknown:
        raise ChangeInvalid(f"Unknown fields: {', '.join(sorted(unknown))}")

    # Start with model defaults for optional fields
    defaults = {}
    for field in _SHOP_FIELDS:
        model_field = Shop._meta.get_field(field)
        if model_field.has_default() or model_field.blank:
            defaults[field] = model_field.get_default() if model_field.has_default() else ""

    # Merge raw over defaults
    data = {**defaults, **raw}

    # Strip name
    if "name" in data and isinstance(data["name"], str):
        data["name"] = data["name"].strip()

    # Bind form and validate
    form = ShopForm(data)
    if not form.is_valid():
        # Convert form errors to a flat dict
        errors = {}
        for field, messages in form.errors.items():
            errors[field] = messages[0] if messages else "Invalid"
        raise ChangeInvalid("Validation failed", errors=errors)

    cleaned = form.cleaned_data

    # Enforce text limits (model has max_length=200 for name, TextField for others)
    name = cleaned.get("name", "")
    if len(name) > 200:
        raise ChangeInvalid(
            "Name exceeds 200 characters",
            errors={"name": "Name exceeds 200 characters"},
        )
    for field in ("description", "keeper_description"):
        value = cleaned.get(field, "")
        if len(value) > 5000:
            raise ChangeInvalid(
                f"{field} exceeds 5000 characters",
                errors={field: f"{field} exceeds 5000 characters"},
            )

    # Name clash check (case-insensitive)
    if Shop.objects.for_club(club).filter(name__iexact=name).exists():
        existing = Shop.objects.for_club(club).get(name__iexact=name)
        raise ChangeInvalid(
            f"Shop name already exists (id={existing.pk})",
            errors={"name": f"Shop name already exists (id={existing.pk})"},
        )

    # Return only the 11 form fields, no club
    return {k: cleaned[k] for k in _SHOP_FIELDS if k in cleaned}


def snapshot(club, cleaned: dict) -> dict:
    """Snapshot before state. Empty for a new shop."""
    return {}


def apply(change, actor) -> None:
    """Create the Shop. Implemented in T4."""
    raise NotImplementedError("shop_create.apply is not implemented yet")


def undo(change, actor) -> None:
    """Delete the Shop if untouched. Implemented in T4."""
    raise NotImplementedError("shop_create.undo is not implemented yet")


def diff(change) -> list[DiffRow]:
    """Return one DiffRow per field in fixed order, with choice labels."""
    from shops.models import Shop

    rows = []
    payload = change.payload or {}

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

    return rows


shop_create = ChangeKind(
    key="shop_create",
    label="Create shop",
    validate=validate,
    snapshot=snapshot,
    apply=apply,
    undo=undo,
    diff=diff,
)

# Register this kind
register(shop_create)
