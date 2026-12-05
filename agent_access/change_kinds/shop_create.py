"""The shop_create change kind."""

from . import register
from .base import ChangeInvalid, ChangeKind, ChangeNotUndoable, DiffRow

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

    # Blank look values fall back to the model default (parchment / hooded_trader /
    # general_store) so an explicit blank means "use the default".
    for field in ("color", "silhouette", "building"):
        if raw.get(field) in ("", None):
            raw.pop(field, None)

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
        # Convert form errors to a flat dict. For the shop look fields, list the
        # valid choices so a bad value's error names every allowed value.
        errors = {}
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


def _shop_fields(shop) -> dict:
    """Read the 11 shop fields back from the saved row (JSON safe)."""
    return {field: getattr(shop, field) for field in _SHOP_FIELDS}


def apply(change, actor):
    """Create the Shop in the change's club, store `applied`, return the shop.

    Re-checks the name clash (case-insensitive) in the club. A clash raises
    ChangeInvalid and the service leaves the change pending.
    """
    from shops.models import Shop

    fields = {k: change.effective_payload[k] for k in _SHOP_FIELDS}

    clash = Shop.objects.for_club(change.club).filter(name__iexact=fields["name"]).first()
    if clash is not None:
        raise ChangeInvalid(f"Shop name already exists (id={clash.pk})")

    shop = Shop.objects.create(club=change.club, **fields)
    change.applied = _shop_fields(shop)
    return shop


def undo(change, actor) -> None:
    """Delete the shop if it is untouched; otherwise raise ChangeNotUndoable.

    Checks, in order: approved status, shop exists, not edited after apply,
    no stock, not in a rotation, not a favourite, no ledger history.
    """
    from django.contrib.contenttypes.models import ContentType

    from ledger.models import LedgerEntry
    from shops.models import FavoriteShop, Shop, ShopStock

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

    # 3. Refuse edits: live fields must match what apply stored.
    if _shop_fields(shop) != change.applied:
        raise ChangeNotUndoable("The shop was edited after it was created")

    # 4. Refuse if the shop has stock.
    if ShopStock.objects.filter(shop=shop).exists():
        raise ChangeNotUndoable("The shop has stock")

    # 5. Refuse if the shop is in a rotation.
    if shop.rotations.exists():
        raise ChangeNotUndoable("The shop is in a rotation")

    # 6. Refuse if the shop is a favourite.
    shop_ct = ContentType.objects.get_for_model(Shop)
    if FavoriteShop.objects.filter(content_type=shop_ct, object_id=shop.pk).exists():
        raise ChangeNotUndoable("The shop is a favourite")

    # 7. Refuse if the shop has ledger history (its FK is PROTECT; check first).
    if LedgerEntry.objects.filter(shop=shop).exists():
        raise ChangeNotUndoable("The shop has ledger history")

    shop.delete()


def diff(change) -> list[DiffRow]:
    """Return one DiffRow per field in fixed order, with choice labels."""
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
