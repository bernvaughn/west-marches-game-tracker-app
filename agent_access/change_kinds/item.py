"""Shared helpers for the item change kinds.

Not a registered change kind itself. Holds the field list, item lookup,
text/rarity/magic/weight/stack rules, loot-table validation, item_fields(item)
and item_slots(item) snapshots, apply_fields, replace_slots.
"""

from decimal import Decimal, InvalidOperation

from agent_access.mcp.limits import (
    MAGIC_TYPES,
    MAX_DESCRIPTION,
    MAX_INT,
    MAX_SLOT_OPTIONS,
    MAX_SLOTS,
    MAX_SYMBOL,
    MAX_UNIT_NAME,
    RARITIES,
)
from items.coin_range import validate_coin_range
from items.leaves_behind import (
    MAX_LEAVES_BEHIND_QTY,
    validate_leaves_behind_target,
)
from items.models import ContainerSlot, ContainerSlotOption, Item
from items.weights import format_weight  # noqa: F401 (re-exported)

from .base import ChangeInvalid, ChangeNotUndoable, validate_name  # noqa: F401 (re-exported)


def item_tag_names(item) -> list[str]:
    """Sorted names of the item's tags."""
    return sorted(item.tags.values_list("name", flat=True))


def _tags_by_name(club, names):
    from items.models import ItemTag, normalize_tag_name

    by_name = {normalize_tag_name(tag.name): tag for tag in ItemTag.objects.filter(club=club)}
    return [(name, by_name.get(normalize_tag_name(name))) for name in names]


def _tag_error(message):
    return ChangeInvalid(message, errors={"tags": message})


def clean_proposed_tags(club, names, current=()) -> list[str]:
    """Clean a proposed tag list. An unknown name is allowed.

    A new name is lower case. A known name takes its stored spelling. A retired tag
    is refused unless ``current`` (the item's tag names now) has it.
    """
    if not isinstance(names, list) or not all(isinstance(n, str) for n in names):
        raise _tag_error("tags must be a list of tag names.")
    from items.models import normalize_tag_name

    current_lower = {normalize_tag_name(name) for name in current}
    result = []
    seen = set()
    for raw, tag in _tags_by_name(club, names):
        name = raw.strip()
        if not name or len(name) > 40:
            raise _tag_error("tags: A tag name must be 1 to 40 characters.")
        if normalize_tag_name(name) in seen:
            raise _tag_error(f'tags: Tag "{name}" is listed twice.')
        seen.add(normalize_tag_name(name))
        if tag is not None:
            if tag.retired and normalize_tag_name(name) not in current_lower:
                raise _tag_error(f'tags: Tag "{tag.name}" is retired.')
            name = tag.name
        else:
            name = normalize_tag_name(name)
        result.append(name)
    return result


def tag_rows(club, names) -> list[dict]:
    """One row per name for a preview: the name and whether no such tag exists yet."""
    from items.models import normalize_tag_name

    rows = []
    for name, tag in _tags_by_name(club, names or []):
        row = {
            "name": tag.name if tag is not None else normalize_tag_name(name),
            "new": tag is None,
        }
        if tag is not None:
            row["color"] = tag.pill_color
        rows.append(row)
    return rows


def new_tag_names(club, names) -> list[str]:
    """The names that no tag in the club has yet."""
    return [row["name"] for row in tag_rows(club, names) if row["new"]]


def tags_for_apply(club, names, current=()):
    """ItemTag rows for names. A missing tag is created once (ignoring case).

    A tag retired since the proposal is refused unless ``current`` has it.
    """
    from items.models import ItemTag, normalize_tag_name, tag_named

    current_lower = {normalize_tag_name(name) for name in current}
    tags = []
    for raw in names:
        name = normalize_tag_name(raw)
        tag = tag_named(ItemTag.objects.filter(club=club), name).first()
        if tag is None:
            tag = ItemTag.objects.create(club=club, name=name)
        if tag.retired and name not in current_lower:
            raise _tag_error(
                f'Tag "{tag.name}" was retired after this was proposed. Propose again without it.'
            )
        tags.append(tag)
    return tags


def tags_for_undo(club, names):
    """ItemTag rows to restore. A retired tag is fine; a deleted one refuses the undo."""
    tags = []
    for name, tag in _tags_by_name(club, names):
        if tag is None:
            raise ChangeNotUndoable(f'Tag "{name}" no longer exists.')
        tags.append(tag)
    return tags


def format_tag_names(names, new=()) -> str:
    """Tag names for a diff cell. A name in ``new`` gets " (new)"."""
    if not names:
        return "—"
    new_lower = {name.lower() for name in new}
    return ", ".join(
        f"{name} (new)" if name.lower() in new_lower else name
        for name in sorted(names, key=str.lower)
    )


def convert_legacy_traits(raw, item=None, *, tags=None, description=None):
    """Turn a legacy ``traits`` key into tags and description extras.

    No ``traits`` key: ``raw`` comes back unchanged. A create passes no item:
    the names join ``raw["tags"]``. An update passes the item (or its ``tags``
    and ``description``): the base is ``raw["tags"]``, else the item's tags, so
    it adds tags and never removes them. A description extra already in the
    text is not added twice.
    """
    if "traits" not in raw:
        return raw
    from items.trait_conversion import append_to_description, split_traits

    raw = dict(raw)
    names, extras = split_traits(raw.pop("traits"))
    is_update = item is not None or tags is not None
    if isinstance(raw.get("tags"), list):
        base = list(raw["tags"])
    elif is_update:
        base = list(tags) if tags is not None else item_tag_names(item)
    else:
        base = []
    from items.models import normalize_tag_name

    known = {normalize_tag_name(name) for name in base if isinstance(name, str)}
    for name in names:
        if normalize_tag_name(name) not in known:
            known.add(normalize_tag_name(name))
            base.append(name)
    if names or is_update or "tags" in raw:
        raw["tags"] = base
    if "description" in raw:
        text = raw["description"]
    elif description is not None:
        text = description
    else:
        text = item.description if item is not None else ""
    if not isinstance(text, str):
        return raw
    extras = [extra for extra in extras if extra not in text]
    if extras:
        raw["description"] = append_to_description(text, extras)
    return raw


def normalize_legacy_snapshot(fields, tags, item):
    """Bring a snapshot with ``fields["traits"]`` to the tag shape.

    Returns ``(fields, tags)`` with the traits key removed.
    """
    if "traits" not in fields:
        return fields, tags
    from items.trait_conversion import append_to_description, split_traits

    fields = dict(fields)
    traits = fields.pop("traits")
    if not traits:
        return fields, tags
    names, extras = split_traits(traits)
    fields["description"] = append_to_description(fields.get("description", ""), extras)
    if tags is not None:
        from items.models import normalize_tag_name

        known = {normalize_tag_name(name) for name in tags}
        tags = sorted([*tags, *(n for n in names if normalize_tag_name(n) not in known)])
    return fields, tags


def same_tag_names(left, right) -> bool:
    """True when two tag name lists match as sets ignoring case."""
    from items.models import normalize_tag_name

    return {normalize_tag_name(n) for n in left} == {normalize_tag_name(n) for n in right}


def item_names(club, item_ids):
    """Return {pk: name} for the given item ids in the club."""
    if not item_ids:
        return {}
    return {item.pk: item.name for item in Item.objects.for_club(club).filter(pk__in=item_ids)}


# All fields an item can have in a proposal
ITEM_FIELDS = [
    "name",
    "symbol",
    "description",
    "details",
    "gm_details",
    "rarity",
    "magic_type",
    "value_cp",
    "weight_lb",
    "weight_units",
    "is_container",
    "is_stacked",
    "no_starting_equipment",
    "unit_name",
    "value_units",
    "slots",
    "coins_min_cp",
    "coins_max_cp",
    "coins_round_cp",
    "leaves_behind_item_id",
    "leaves_behind_qty",
    "armor_base_ac",
    "armor_dex",
    "ac_bonus",
    "tags",
]

ARMOR_KEYS = ("armor_base_ac", "armor_dex", "ac_bonus")
ARMOR_DEFAULTS = {"armor_base_ac": None, "armor_dex": "", "ac_bonus": None}


def saved_payload_to_raw(raw: dict) -> dict:
    """Turn a saved proposal payload back into the form agents send.

    A saved proposal keeps cleaned values. The review page posts every saved
    key back, so validate sees them. Two differ from what an agent sends:
    the weight is saved as `weight_hundredth_lb`, and a non-container item
    saves an empty `slots` list. Convert both so a saved proposal can be
    edited and approved.
    """
    raw = dict(raw)
    if "weight_hundredth_lb" in raw:
        hundredths = raw.pop("weight_hundredth_lb")
        if "weight_lb" not in raw:
            raw["weight_lb"] = _weight_lb(hundredths) if isinstance(hundredths, int) else hundredths
    if raw.get("slots") == [] and "is_container" in raw and not raw["is_container"]:
        del raw["slots"]
    return raw


def item_fields(item) -> dict:
    """Read an Item's proposal fields as JSON-safe values."""
    return {
        "name": item.name,
        "symbol": item.symbol,
        "description": item.description,
        "details": item.details,
        "gm_details": item.gm_details,
        "rarity": item.rarity,
        "magic_type": item.magic_type,
        "value_cp": item.value_cp,
        "weight_lb": _weight_lb(item.weight_hundredth_lb),
        "weight_units": item.weight_units,
        "is_container": item.is_container,
        "is_stacked": item.is_stacked,
        "no_starting_equipment": item.no_starting_equipment,
        "unit_name": item.unit_name,
        "value_units": item.value_units,
        "coins_min_cp": item.coins_min_cp,
        "coins_max_cp": item.coins_max_cp,
        "coins_round_cp": item.coins_round_cp,
        "leaves_behind_item_id": item.leaves_behind_id,
        "leaves_behind_qty": item.leaves_behind_qty,
        "armor_base_ac": item.armor_base_ac,
        "armor_dex": item.armor_dex,
        "ac_bonus": item.ac_bonus,
    }


def with_armor_defaults(fields: dict) -> dict:
    """Return a copy of a snapshot with the armor keys an old snapshot lacks."""
    return {**ARMOR_DEFAULTS, **fields}


def _armor_int(raw, key, message):
    """Return an int, or None for blank. Raise ChangeInvalid on other values."""
    value = raw[key]
    if value is None or value == "":
        return None
    if not isinstance(value, bool):
        if isinstance(value, int):
            return value
        if isinstance(value, str):
            try:
                return int(value.strip())
            except ValueError:
                pass
    raise ChangeInvalid(message, errors={key: message})


def clean_armor(raw: dict, current: dict | None = None) -> dict:
    """Clean the armor keys in ``raw`` and check them with items.armor.armor_errors.

    ``current`` holds the item's values on update. Create starts from the defaults.
    Update returns only the keys in ``raw``. Create returns all three.
    """
    from items import armor

    merged = {**ARMOR_DEFAULTS, **(current or {})}
    cleaned = {}
    if "armor_base_ac" in raw:
        cleaned["armor_base_ac"] = _armor_int(
            raw, "armor_base_ac", "Base AC must be a whole number."
        )
    if "ac_bonus" in raw:
        cleaned["ac_bonus"] = _armor_int(raw, "ac_bonus", "The AC bonus must be a whole number.")
    if "armor_dex" in raw:
        try:
            if raw["armor_dex"] is not None and not isinstance(raw["armor_dex"], str):
                raise ValueError
            cleaned["armor_dex"] = armor.parse_dex(raw["armor_dex"])
        except ValueError as exc:
            message = "Unknown Dexterity rule."
            raise ChangeInvalid(message, errors={"armor_dex": message}) from exc
    merged.update(cleaned)
    errors = armor.armor_errors(merged["armor_base_ac"], merged["armor_dex"], merged["ac_bonus"])
    if errors:
        raise ChangeInvalid("; ".join(errors.values()), errors=errors)
    if current is not None:
        return cleaned
    return {key: merged[key] for key in ARMOR_KEYS}


def armor_text(values: dict) -> str:
    """Return armor values in words, or a dash when there are none."""
    from types import SimpleNamespace

    from items import armor

    return armor.describe(SimpleNamespace(**{**ARMOR_DEFAULTS, **values})) or "—"


def item_slots(item) -> list[dict]:
    """Read an Item's slots and options as a JSON-safe list."""
    slots_data = []
    for slot in item.slots.prefetch_related("options__item").order_by("position", "id"):
        options_data = []
        for opt in slot.options.all():
            options_data.append(
                {
                    "item_id": opt.item_id,
                    "qty_min": opt.qty_min,
                    "qty_max": opt.qty_max,
                    "weight": opt.weight,
                }
            )
        slots_data.append(
            {
                "chance_pct": slot.chance_pct,
                "unknown": slot.unknown,
                "options": options_data,
            }
        )
    return slots_data


def _weight_lb(hundredths):
    """Convert hundredths of lb to a 2-decimal string, or None if blank."""
    if hundredths is None:
        return None
    # Use Decimal for exact 2-decimal representation
    return str(Decimal(hundredths) / Decimal("100"))


def validate_weight_lb(value):
    """Validate and parse a weight string into hundredths (int) or None for empty/blank."""
    if value is None or value == "":
        return None
    try:
        d = Decimal(str(value))
    except (InvalidOperation, ValueError) as err:
        raise ChangeInvalid(
            "weight_lb must be a number with up to 2 decimal places.",
            errors={"weight_lb": "weight_lb must be a number with up to 2 decimal places."},
        ) from err
    if d < 0:
        raise ChangeInvalid(
            "weight_lb must be 0 or more.",
            errors={"weight_lb": "weight_lb must be 0 or more."},
        )
    # Check decimal places
    if d.as_tuple().exponent < -2:
        raise ChangeInvalid(
            "weight_lb must have at most 2 decimal places.",
            errors={"weight_lb": "weight_lb must have at most 2 decimal places."},
        )
    hundredths = int((d * Decimal("100")).quantize(Decimal("1")))
    if hundredths > MAX_INT:
        raise ChangeInvalid(
            f"weight_lb exceeds the maximum of {MAX_INT / 100:.2f} lb.",
            errors={"weight_lb": f"weight_lb exceeds the maximum of {MAX_INT / 100:.2f} lb."},
        )
    return hundredths


def active_name_clash(club, name, exclude_pk=None):
    """Return the active item in the club with this name (case-insensitive)."""
    qs = Item.objects.for_club(club).filter(retired=False, name__iexact=name)
    if exclude_pk is not None:
        qs = qs.exclude(pk=exclude_pk)
    return qs.first()


def validate_text_field(value, field_name, max_len=MAX_DESCRIPTION):
    """Validate a text field: at most max_len characters."""
    text = value or ""
    if len(text) > max_len:
        raise ChangeInvalid(
            f"{field_name} exceeds {max_len} characters",
            errors={field_name: f"{field_name} exceeds {max_len} characters"},
        )
    return text


def validate_symbol(value):
    """Validate symbol: at most 8 characters."""
    text = value or ""
    if len(text) > MAX_SYMBOL:
        raise ChangeInvalid(
            f"symbol must be at most {MAX_SYMBOL} characters",
            errors={"symbol": f"symbol must be at most {MAX_SYMBOL} characters"},
        )
    return text


def validate_unit_name(value):
    """Validate unit_name: at most 40 characters."""
    text = value or ""
    if len(text) > MAX_UNIT_NAME:
        raise ChangeInvalid(
            f"unit_name must be at most {MAX_UNIT_NAME} characters",
            errors={"unit_name": f"unit_name must be at most {MAX_UNIT_NAME} characters"},
        )
    return text


def validate_rarity(value):
    """Validate rarity: must be a stored key or blank."""
    if value == "" or value is None:
        return ""
    if value not in RARITIES:
        raise ChangeInvalid(
            f"Invalid rarity: {value}. Must be one of the allowed rarity keys.",
            errors={"rarity": f"Invalid rarity: {value}."},
        )
    return value


def validate_magic_type(value):
    """Validate magic_type: must be a stored key or blank."""
    if value == "" or value is None:
        return ""
    if value not in MAGIC_TYPES:
        raise ChangeInvalid(
            f"Invalid magic_type: {value}. Must be one of the allowed magic type keys.",
            errors={"magic_type": f"Invalid magic_type: {value}."},
        )
    return value


def validate_value_cp(value):
    """Validate value_cp: whole number, 0 to MAX_INT; bool refused."""
    if isinstance(value, bool):
        raise ChangeInvalid(
            "value_cp must be a whole number of copper pieces, 0 or more.",
            errors={"value_cp": "value_cp must be a whole number of copper pieces, 0 or more."},
        )
    try:
        val = int(value)
    except (TypeError, ValueError) as err:
        raise ChangeInvalid(
            "value_cp must be a whole number of copper pieces, 0 or more.",
            errors={"value_cp": "value_cp must be a whole number of copper pieces, 0 or more."},
        ) from err
    if val < 0:
        raise ChangeInvalid(
            "value_cp must be 0 or more.",
            errors={"value_cp": "value_cp must be 0 or more."},
        )
    if val > MAX_INT:
        raise ChangeInvalid(
            f"value_cp exceeds the maximum of {MAX_INT}.",
            errors={"value_cp": f"value_cp exceeds the maximum of {MAX_INT}."},
        )
    return val


def validate_value_units(value):
    """Validate value_units: whole number, 1 to MAX_INT."""
    try:
        val = int(value)
    except (TypeError, ValueError) as err:
        raise ChangeInvalid(
            "value_units must be a whole number of 1 or more.",
            errors={"value_units": "value_units must be a whole number of 1 or more."},
        ) from err
    if val < 1:
        raise ChangeInvalid(
            "value_units must be 1 or more.",
            errors={"value_units": "value_units must be 1 or more."},
        )
    if val > MAX_INT:
        raise ChangeInvalid(
            f"value_units exceeds the maximum of {MAX_INT}.",
            errors={"value_units": f"value_units exceeds the maximum of {MAX_INT}."},
        )
    return val


def validate_weight_units(value):
    """Validate weight_units: whole number, 1 to MAX_INT."""
    try:
        val = int(value)
    except (TypeError, ValueError) as err:
        raise ChangeInvalid(
            "weight_units must be a whole number of 1 or more.",
            errors={"weight_units": "weight_units must be a whole number of 1 or more."},
        ) from err
    if val < 1:
        raise ChangeInvalid(
            "weight_units must be 1 or more.",
            errors={"weight_units": "weight_units must be 1 or more."},
        )
    if val > MAX_INT:
        raise ChangeInvalid(
            f"weight_units exceeds the maximum of {MAX_INT}.",
            errors={"weight_units": f"weight_units exceeds the maximum of {MAX_INT}."},
        )
    return val


def validate_stack_rules(is_stacked, unit_name, value_units, weight_units, is_container):
    """Validate stacked/container rules (mirror the form)."""
    if is_stacked and is_container:
        raise ChangeInvalid(
            "An item is a container or stacked, never both.",
            errors={"is_stacked": "An item is a container or stacked, never both."},
        )
    if is_stacked and not unit_name:
        raise ChangeInvalid(
            "A stacked item needs a unit name.",
            errors={"unit_name": "A stacked item needs a unit name."},
        )
    if not is_stacked and (unit_name or value_units != 1 or weight_units != 1):
        msg = (
            "A non-stacked item cannot have a unit name, value_units, or weight_units other than 1."
        )
        raise ChangeInvalid(
            msg,
            errors={"is_stacked": msg},
        )


def validate_slots(club, is_container, slots, container_pk=None, allow_empty=False):
    """Validate a container's loot table.

    Returns a cleaned list of slots with options containing item_id, qty_min,
    qty_max, weight. Each slot has chance_pct (1-100, default 100), unknown
    (default false), and options (1 to MAX_SLOT_OPTIONS). Each option item is
    a non-retired catalogue item of this club, not the container itself.

    When ``allow_empty`` is true, a new container with no slots is allowed
    (for example a coin bag with a coin range but no loot slots).
    """
    if not is_container:
        if slots is not None:
            raise ChangeInvalid(
                "slots is only allowed when is_container is true.",
                errors={"slots": "slots is only allowed when is_container is true."},
            )
        return []

    if slots is None:
        slots = []

    if not isinstance(slots, list):
        raise ChangeInvalid(
            "slots must be a list.",
            errors={"slots": "slots must be a list."},
        )

    if len(slots) > MAX_SLOTS:
        raise ChangeInvalid(
            f"slots exceeds the maximum of {MAX_SLOTS}.",
            errors={"slots": f"slots exceeds the maximum of {MAX_SLOTS}."},
        )

    # New container must have at least one slot (unless allow_empty)
    if container_pk is None and len(slots) == 0 and not allow_empty:
        raise ChangeInvalid(
            "A new container needs at least one slot.",
            errors={"slots": ["A new container needs at least one slot."]},
        )

    cleaned_slots = []
    for i, slot in enumerate(slots):
        slot_num = i + 1
        if not isinstance(slot, dict):
            raise ChangeInvalid(
                f"Slot {slot_num} must be an object.",
                errors={"slots": f"Slot {slot_num} must be an object."},
            )

        chance_pct = slot.get("chance_pct", 100)
        if (
            isinstance(chance_pct, bool)
            or not isinstance(chance_pct, int)
            or not (1 <= chance_pct <= 100)
        ):
            raise ChangeInvalid(
                f"Slot {slot_num}: chance_pct must be an integer from 1 to 100.",
                errors={"slots": f"Slot {slot_num}: chance_pct must be an integer from 1 to 100."},
            )

        unknown = slot.get("unknown", False)
        if not isinstance(unknown, bool):
            raise ChangeInvalid(
                f"Slot {slot_num}: unknown must be a boolean.",
                errors={"slots": f"Slot {slot_num}: unknown must be a boolean."},
            )

        options = slot.get("options", [])
        if not isinstance(options, list):
            raise ChangeInvalid(
                f"Slot {slot_num}: options must be a list.",
                errors={"slots": f"Slot {slot_num}: options must be a list."},
            )

        if not options:
            msg = (
                f"Slot {slot_num} has no options. "
                f"A new container needs at least one option per slot."
            )
            raise ChangeInvalid(
                msg,
                errors={"slots": f"Slot {slot_num} has no options."},
            )

        if len(options) > MAX_SLOT_OPTIONS:
            msg = f"Slot {slot_num}: options exceeds the maximum of {MAX_SLOT_OPTIONS}."
            raise ChangeInvalid(
                msg,
                errors={"slots": msg},
            )

        cleaned_options = []
        for j, opt in enumerate(options):
            opt_num = j + 1
            if not isinstance(opt, dict):
                raise ChangeInvalid(
                    f"Slot {slot_num}, option {opt_num} must be an object.",
                    errors={"slots": f"Slot {slot_num}, option {opt_num} must be an object."},
                )

            item_id = opt.get("item_id")
            if item_id is None:
                raise ChangeInvalid(
                    f"Slot {slot_num}, option {opt_num}: item_id is required.",
                    errors={"slots": f"Slot {slot_num}, option {opt_num}: item_id is required."},
                )

            try:
                item_id = int(item_id)
            except (TypeError, ValueError) as err:
                raise ChangeInvalid(
                    f"Slot {slot_num}, option {opt_num}: item_id must be an integer.",
                    errors={
                        "slots": f"Slot {slot_num}, option {opt_num}: item_id must be an integer."
                    },
                ) from err

            option_item = Item.objects.for_club(club).filter(pk=item_id).first()
            if option_item is None:
                msg = (
                    f"Slot {slot_num}, option {opt_num}: item with id {item_id} "
                    f"not found in this club."
                )
                raise ChangeInvalid(
                    msg,
                    errors={"slots": msg},
                )
            if option_item.retired:
                msg = (
                    f"Slot {slot_num}, option {opt_num}: item '{option_item.name}' "
                    f"is retired and cannot be added."
                )
                raise ChangeInvalid(
                    msg,
                    errors={"slots": f"Slot {slot_num}, option {opt_num}: item is retired."},
                )
            if container_pk is not None and option_item.pk == container_pk:
                msg = f"Slot {slot_num}, option {opt_num}: a container cannot contain itself."
                raise ChangeInvalid(
                    msg,
                    errors={"slots": msg},
                )

            qty_min = opt.get("qty_min", 1)
            if isinstance(qty_min, bool) or not isinstance(qty_min, int):
                msg = f"Slot {slot_num}, option {opt_num}: qty_min must be an integer of 1 or more."
                raise ChangeInvalid(
                    msg,
                    errors={"slots": msg},
                )
            try:
                qty_min = int(qty_min)
            except (TypeError, ValueError) as err:
                msg = f"Slot {slot_num}, option {opt_num}: qty_min must be an integer of 1 or more."
                raise ChangeInvalid(
                    msg,
                    errors={"slots": msg},
                ) from err
            if qty_min < 1:
                msg = f"Slot {slot_num}, option {opt_num}: qty_min must be 1 or more."
                raise ChangeInvalid(
                    msg,
                    errors={"slots": msg},
                )
            if qty_min > MAX_INT:
                msg = (
                    f"Slot {slot_num}, option {opt_num}: qty_min exceeds the maximum of {MAX_INT}."
                )
                raise ChangeInvalid(
                    msg,
                    errors={"slots": msg},
                )

            qty_max = opt.get("qty_max", qty_min)
            if isinstance(qty_max, bool) or not isinstance(qty_max, int):
                raise ChangeInvalid(
                    f"Slot {slot_num}, option {opt_num}: qty_max must be an integer.",
                    errors={
                        "slots": f"Slot {slot_num}, option {opt_num}: qty_max must be an integer."
                    },
                )
            try:
                qty_max = int(qty_max)
            except (TypeError, ValueError) as err:
                msg = f"Slot {slot_num}, option {opt_num}: qty_max must be an integer."
                raise ChangeInvalid(
                    msg,
                    errors={"slots": msg},
                ) from err
            if qty_max < qty_min:
                msg = f"Slot {slot_num}, option {opt_num}: qty_max must be >= qty_min."
                raise ChangeInvalid(
                    msg,
                    errors={"slots": msg},
                )
            if qty_max > MAX_INT:
                msg = (
                    f"Slot {slot_num}, option {opt_num}: qty_max exceeds the maximum of {MAX_INT}."
                )
                raise ChangeInvalid(
                    msg,
                    errors={"slots": msg},
                )

            weight = opt.get("weight", 1)
            if isinstance(weight, bool) or not isinstance(weight, int):
                msg = f"Slot {slot_num}, option {opt_num}: weight must be an integer of 1 or more."
                raise ChangeInvalid(
                    msg,
                    errors={"slots": msg},
                )
            try:
                weight = int(weight)
            except (TypeError, ValueError) as err:
                msg = f"Slot {slot_num}, option {opt_num}: weight must be an integer of 1 or more."
                raise ChangeInvalid(
                    msg,
                    errors={"slots": msg},
                ) from err
            if weight < 1:
                msg = f"Slot {slot_num}, option {opt_num}: weight must be 1 or more."
                raise ChangeInvalid(
                    msg,
                    errors={"slots": msg},
                )
            if weight > MAX_INT:
                msg = f"Slot {slot_num}, option {opt_num}: weight exceeds the maximum of {MAX_INT}."
                raise ChangeInvalid(
                    msg,
                    errors={"slots": msg},
                )

            cleaned_options.append(
                {
                    "item_id": option_item.pk,
                    "qty_min": qty_min,
                    "qty_max": qty_max,
                    "weight": weight,
                }
            )

        cleaned_slots.append(
            {
                "chance_pct": chance_pct,
                "unknown": unknown,
                "options": cleaned_options,
            }
        )

    # After all slots cleaned, run container config validation (depth, cycles, cross-club)
    # Check depth and cycles using the proposed slots and existing database
    validate_container_slots_config(club, cleaned_slots, container_pk)

    return cleaned_slots


def validate_container_slots_config(club, cleaned_slots, container_pk=None):
    """Validate a container's slot configuration for depth and cycles.

    Uses the cleaned slots data and checks against existing containers in the database.
    Raises ChangeInvalid if validation fails.
    """
    from items.containers import MAX_DEPTH

    # Build a graph of container -> child containers for the proposed container
    # and all existing containers in the club.
    # We'll check cycles and depth by traversing this graph.

    # Get existing container children from database
    # Exclude the container being updated (container_pk) to allow replacing its slots
    existing_children = {}
    existing_parents = {}
    for slot in (
        ContainerSlot.objects.filter(container__club=club)
        .select_related("container")
        .prefetch_related("options__item")
    ):
        container_id = slot.container_id
        if container_pk is not None and container_id == container_pk:
            continue
        for opt in slot.options.all():
            if opt.item.is_container:
                existing_children.setdefault(container_id, set()).add(opt.item_id)
                existing_parents.setdefault(opt.item_id, set()).add(container_id)

    # Add proposed container's children
    proposed_children = set()
    for slot in cleaned_slots:
        for opt in slot["options"]:
            if Item.objects.for_club(club).filter(pk=opt["item_id"], is_container=True).exists():
                proposed_children.add(opt["item_id"])

    # The proposed container's ID (use a negative number to avoid collision)
    proposed_id = container_pk or -1

    # Check self-containment
    if proposed_id in proposed_children:
        raise ChangeInvalid(
            "Container contains itself.",
            errors={"slots": ["A container cannot contain itself."]},
        )

    # Check cycles using DFS
    def has_cycle(start, target, visited, graph):
        """Check if target is reachable from start in graph."""
        if start == target:
            return True
        if start in visited:
            return False
        visited.add(start)
        for child in graph.get(start, set()):
            if has_cycle(child, target, visited, graph):
                return True
        return False

    # Build full graph for cycle detection
    full_graph = {}
    for k, v in existing_children.items():
        full_graph[k] = set(v)
    full_graph[proposed_id] = proposed_children

    # Check if proposed container creates a cycle with existing containers
    for existing_id in existing_children:
        if has_cycle(proposed_id, existing_id, set(), full_graph) and has_cycle(
            existing_id, proposed_id, set(), full_graph
        ):
            raise ChangeInvalid(
                "Container creates a cycle with existing container.",
                errors={"slots": ["Container nesting creates a cycle."]},
            )

    # Check depth
    def get_depth_down(node, graph, memo, visiting):
        if node in memo:
            return memo[node]
        if node in visiting:
            # Cycle detected - return a large depth to trigger the depth check
            return MAX_DEPTH + 1
        if node not in graph or not graph[node]:
            memo[node] = 1
            return 1
        visiting.add(node)
        best = 1
        for child in graph[node]:
            best = max(best, 1 + get_depth_down(child, graph, memo, visiting))
        visiting.discard(node)
        memo[node] = best
        return best

    def get_depth_up(node, graph, memo, visiting):
        if node in memo:
            return memo[node]
        if node in visiting:
            # Cycle detected
            return MAX_DEPTH + 1
        parents = existing_parents.get(node, set())
        if not parents:
            memo[node] = 1
            return 1
        visiting.add(node)
        best = 1
        for parent in parents:
            best = max(best, 1 + get_depth_up(parent, graph, memo, visiting))
        visiting.discard(node)
        memo[node] = best
        return best

    down = get_depth_down(proposed_id, full_graph, {}, set())
    up = get_depth_up(proposed_id, existing_parents, {}, set())
    if down + up - 1 > MAX_DEPTH:
        raise ChangeInvalid(
            f"Container nesting depth {down + up - 1} exceeds the maximum of {MAX_DEPTH}.",
            errors={"slots": [f"Container nesting depth exceeds the maximum of {MAX_DEPTH}."]},
        )

    return True


def validate_leaves_behind_fields(club, raw, item=None, current=None):
    """Validate leaves_behind_item_id / leaves_behind_qty from raw input.

    ``item`` is the item being updated (None on create). ``current`` holds the
    item's current values; unset keys keep them. Returns a cleaned dict with
    ``leaves_behind_item_id`` (int or None) and ``leaves_behind_qty`` (int).
    A blank string or None for leaves_behind_item_id clears the link.
    Raises ChangeInvalid naming the offending field.
    """
    from django.core.exceptions import ValidationError

    current = current or {}

    def eff(key, fallback):
        if key in raw:
            return raw[key]
        return current.get(key, fallback)

    # Quantity: whole number 1..MAX_LEAVES_BEHIND_QTY; bool refused; blank
    # means the default of 1; digit strings accepted (like the coin fields).
    qty_raw = eff("leaves_behind_qty", 1)
    msg = f"leaves_behind_qty must be a whole number from 1 to {MAX_LEAVES_BEHIND_QTY}."
    if isinstance(qty_raw, bool):
        raise ChangeInvalid(msg, errors={"leaves_behind_qty": msg})
    if qty_raw is None or qty_raw == "":
        qty = 1
    else:
        try:
            qty = int(qty_raw)
        except (TypeError, ValueError) as err:
            raise ChangeInvalid(msg, errors={"leaves_behind_qty": msg}) from err
    if not 1 <= qty <= MAX_LEAVES_BEHIND_QTY:
        raise ChangeInvalid(
            f"leaves_behind_qty must be from 1 to {MAX_LEAVES_BEHIND_QTY}.",
            errors={
                "leaves_behind_qty": f"leaves_behind_qty must be from 1 to {MAX_LEAVES_BEHIND_QTY}."
            },
        )

    # Target: blank/None clears; otherwise an item id in this club.
    target_raw = eff("leaves_behind_item_id", None)
    target = None
    if target_raw not in (None, ""):
        if isinstance(target_raw, bool):
            msg = "leaves_behind_item_id must be an item id, not a boolean."
            raise ChangeInvalid(msg, errors={"leaves_behind_item_id": msg})
        if isinstance(target_raw, str) and not target_raw.lstrip("-+").isdigit():
            msg = "leaves_behind_item_id must be an item id."
            raise ChangeInvalid(msg, errors={"leaves_behind_item_id": msg})
        try:
            target_id = int(target_raw)
        except (TypeError, ValueError) as err:
            msg = "leaves_behind_item_id must be an item id."
            raise ChangeInvalid(msg, errors={"leaves_behind_item_id": msg}) from err
        target = Item.objects.for_club(club).filter(pk=target_id).first()
        if target is None:
            msg = f"No item with id {target_id} in this club."
            raise ChangeInvalid(msg, errors={"leaves_behind_item_id": msg})

    # Shared rules: same club, not itself, not retired (unless unchanged), no loops.
    if target is not None:
        check_item = item if item is not None else Item(club=club)
        try:
            validate_leaves_behind_target(check_item, target)
        except ValidationError as exc:
            raise ChangeInvalid(
                "; ".join(exc.messages),
                errors={"leaves_behind_item_id": list(exc.messages)},
            ) from exc

    return {
        "leaves_behind_item_id": target.pk if target is not None else None,
        "leaves_behind_qty": qty,
    }


def apply_fields(item, cleaned):
    """Apply cleaned proposal fields to an Item instance (no save)."""
    item.name = cleaned["name"]
    item.symbol = cleaned.get("symbol", "")
    item.description = cleaned.get("description", "")
    item.details = cleaned.get("details", "")
    item.gm_details = cleaned.get("gm_details", "")
    item.rarity = cleaned.get("rarity", "")
    item.magic_type = cleaned.get("magic_type", "")
    item.value_cp = cleaned.get("value_cp", 0)
    item.weight_hundredth_lb = cleaned.get("weight_hundredth_lb")
    item.weight_units = cleaned.get("weight_units", 1)
    item.is_container = cleaned.get("is_container", False)
    item.is_stacked = cleaned.get("is_stacked", False)
    item.no_starting_equipment = cleaned.get("no_starting_equipment", False)
    item.unit_name = cleaned.get("unit_name", "")
    item.value_units = cleaned.get("value_units", 1)
    item.coins_min_cp = cleaned.get("coins_min_cp")
    item.coins_max_cp = cleaned.get("coins_max_cp")
    item.coins_round_cp = cleaned.get("coins_round_cp")
    if "leaves_behind_item_id" in cleaned:
        item.leaves_behind_id = cleaned["leaves_behind_item_id"]
    if "leaves_behind_qty" in cleaned:
        item.leaves_behind_qty = cleaned["leaves_behind_qty"] or 1
    for key, default in ARMOR_DEFAULTS.items():
        setattr(item, key, cleaned.get(key, default))


def comparable_fields(recorded: dict, current: dict) -> dict:
    """Return `current`, dropping keys `recorded` lacks.

    Old proposals (saved before no_starting_equipment or weight_units existed)
    have no such keys in their snapshots. Comparing the full current dict
    against them would flag new fields as changes. Dropping them from the
    comparison side avoids that without skipping any other field.
    """
    return {k: v for k, v in current.items() if k in recorded}


def replace_slots(item, cleaned_slots):
    """Replace all slots and options on an item with cleaned_slots.

    Deletes existing slots and creates new ones. cleaned_slots comes from
    validate_slots and contains chance_pct, unknown, and options with
    item_id, qty_min, qty_max, weight.
    """
    # Delete existing slots (cascades to options)
    item.slots.all().delete()

    for i, slot_data in enumerate(cleaned_slots):
        slot = ContainerSlot.objects.create(
            container=item,
            chance_pct=slot_data["chance_pct"],
            unknown=slot_data["unknown"],
            position=i,
        )
        for opt_data in slot_data["options"]:
            ContainerSlotOption.objects.create(
                slot=slot,
                item_id=opt_data["item_id"],
                qty_min=opt_data["qty_min"],
                qty_max=opt_data["qty_max"],
                weight=opt_data["weight"],
            )


def validate_coin_fields(raw, is_container, current=None):
    """Validate coin range fields from raw input.

    ``raw`` holds the agent-supplied values for ``coins_min_cp``,
    ``coins_max_cp``, ``coins_round_cp``. ``current`` holds the item's
    current values (used on update to resolve unset keys).

    Returns a cleaned dict with the 3 coin keys (None when unset/blank).
    Raises ChangeInvalid naming the first offending coin field.
    """
    from django.core.exceptions import ValidationError

    # Resolve effective values:
    # - key not in raw: unset -> keep current
    # - key in raw with value None or "": explicit blank -> clear (None)
    # - value is a value: use it
    def eff(key):
        if key not in raw:
            return current.get(key) if current is not None else None
        v = raw[key]
        if v == "" or v is None:
            return None  # explicit blank or None clears
        return v

    min_cp = eff("coins_min_cp")
    max_cp = eff("coins_max_cp")
    round_cp = eff("coins_round_cp")

    # Digit strings are accepted; convert to int
    def to_int_or_none(val, key):
        if val is None:
            return None
        if isinstance(val, bool):
            raise ChangeInvalid(
                f"{key} must be a whole number of copper pieces.",
                errors={key: f"{key} must be a whole number of copper pieces."},
            )
        if isinstance(val, str):
            if val == "":
                return None
            if not val.lstrip("-+").isdigit():
                raise ChangeInvalid(
                    f"{key} must be a whole number of copper pieces.",
                    errors={key: f"{key} must be a whole number of copper pieces."},
                )
            val = int(val)
        if isinstance(val, float):
            raise ChangeInvalid(
                f"{key} must be a whole number of copper pieces.",
                errors={key: f"{key} must be a whole number of copper pieces."},
            )
        if val < 0:
            raise ChangeInvalid(
                f"{key} must be 0 or more.",
                errors={key: f"{key} must be 0 or more."},
            )
        if val > MAX_INT:
            raise ChangeInvalid(
                f"{key} exceeds the maximum of {MAX_INT}.",
                errors={key: f"{key} exceeds the maximum of {MAX_INT}."},
            )
        return val

    min_cp = to_int_or_none(min_cp, "coins_min_cp")
    max_cp = to_int_or_none(max_cp, "coins_max_cp")
    round_cp = to_int_or_none(round_cp, "coins_round_cp")

    # Container check: if range is set but not a container, refuse
    if (min_cp is not None or max_cp is not None or round_cp is not None) and not is_container:
        # Name the first set coin field
        first_field = None
        if min_cp is not None:
            first_field = "coins_min_cp"
        elif max_cp is not None:
            first_field = "coins_max_cp"
        else:
            first_field = "coins_round_cp"
        msg = "A coin range is only allowed on a container. Send blank to clear it."
        raise ChangeInvalid(
            msg,
            errors={first_field: msg},
        )

    # Run validate_coin_range
    try:
        validate_coin_range(min_cp, max_cp, round_cp)
    except ValidationError as exc:
        errors = {}
        for field, msgs in exc.message_dict.items():
            errors[field] = list(msgs)
        raise ChangeInvalid(
            "Invalid coin range.",
            errors=errors,
        ) from exc

    return {
        "coins_min_cp": min_cp,
        "coins_max_cp": max_cp,
        "coins_round_cp": round_cp,
    }


def format_slot_text(slot_data):
    """Format a slot as a text line for diff: 'Slot N: X% (hidden) — Item xA-B wC | ...'."""
    slot_num = slot_data.get("_slot_num", "?")
    chance = slot_data["chance_pct"]
    unknown = " (hidden)" if slot_data["unknown"] else ""
    option_texts = []
    for opt in slot_data["options"]:
        item_name = opt.get("_item_name", f"item:{opt['item_id']}")
        qty = (
            f"x{opt['qty_min']}"
            if opt["qty_min"] == opt["qty_max"]
            else f"x{opt['qty_min']}-{opt['qty_max']}"
        )
        weight = f"w{opt['weight']}"
        option_texts.append(f"{item_name} {qty} {weight}")
    options_str = " | ".join(option_texts)
    return f"Slot {slot_num}: {chance}%{unknown} — {options_str}"


def format_slots_text(slots_data):
    """Format all slots as text lines for diff."""
    if not slots_data:
        return "—"
    return "\n".join(format_slot_text({**s, "_slot_num": i + 1}) for i, s in enumerate(slots_data))
