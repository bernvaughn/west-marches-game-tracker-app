"""Shared rules for enchantment payloads (A54 to A57).

The enchantment kinds (create, update, retire) and the enchanted item kind
build on these helpers: field validation, tag name resolution, the state
snapshot used for stale checks, diff rows, the read serializer and the mapping
from enchanting service errors to ``ChangeInvalid``.
"""

from items.enchanting import EnchantingError
from items.models import Enchantment, ItemTag, normalize_tag_name
from items.rarity import MAGIC
from ledger.coins import format_coins

from ..mcp.limits import MAX_INT, MAX_NAME, MAX_TEXT
from .base import ChangeInvalid, DiffRow, fmt_value

MAX_CHOICE_LABEL = 100

TAG_FIELDS = ("tags_added", "tags_removed", "require_all", "require_any", "require_none")
TEXT_FIELDS = ("description", "gm_details")
BOOL_FIELDS = ("no_starting_equipment", "cannot_be_removed")

ENCHANTMENT_FIELDS = (
    "name_pattern",
    "flat_cp",
    "rarity",
    "description",
    "gm_details",
    *TAG_FIELDS,
    *BOOL_FIELDS,
    "choice_label",
    "choices",
)

RARITY_VALUES = tuple(r.value for r in MAGIC)

DEFAULTS = {
    "flat_cp": 0,
    "rarity": "",
    "description": "",
    "gm_details": "",
    **{field: [] for field in TAG_FIELDS},
    "no_starting_equipment": False,
    "cannot_be_removed": False,
    "choice_label": "",
    "choices": [],
}

FIELD_LABELS = {
    "name_pattern": "Name pattern",
    "flat_cp": "Flat price",
    "rarity": "Rarity",
    "description": "Description",
    "gm_details": "GM details",
    "tags_added": "Tags added",
    "tags_removed": "Tags removed",
    "require_all": "Base needs all of these tags",
    "require_any": "Base needs any of these tags",
    "require_none": "Base needs none of these tags",
    "no_starting_equipment": "Not allowed as starting equipment",
    "cannot_be_removed": "Cannot be removed",
    "choice_label": "Choice label",
    "choices": "Choices",
}


def _fail(field: str, message: str):
    raise ChangeInvalid(message, errors={field: message})


def _clean_text(field: str, value, *, max_len: int = MAX_TEXT) -> str:
    if not isinstance(value, str):
        _fail(field, f"{field} must be a string.")
    value = value.strip()
    if len(value) > max_len:
        _fail(field, f"{field} must be at most {max_len} characters.")
    return value


def tag_queryset(club):
    """Existing, non-retired tags of the club."""
    return ItemTag.objects.filter(club=club, retired=False)


def resolve_tag_names(club, names, field: str) -> list[str]:
    """Return canonical tag names for ``names``, in the order given.

    Matches the club's non-retired tags case-insensitively. An unknown or
    retired name, or a duplicate, is refused.
    """
    if not isinstance(names, list) or not all(isinstance(n, str) for n in names):
        _fail(field, f"{field} must be a list of tag names.")
    by_lower = {normalize_tag_name(tag.name): tag.name for tag in tag_queryset(club)}
    result = []
    seen = set()
    for raw in names:
        name = raw.strip()
        canonical = by_lower.get(normalize_tag_name(name))
        if canonical is None:
            _fail(field, f'{field}: Unknown tag "{name}". Ask a club admin to add it.')
        if normalize_tag_name(canonical) in seen:
            _fail(field, f'{field}: Tag "{canonical}" is listed twice.')
        seen.add(normalize_tag_name(canonical))
        result.append(canonical)
    return result


def tags_for_names(club, names) -> list[ItemTag]:
    """The ``ItemTag`` rows for tag names already checked by ``resolve_tag_names``."""
    by_name = {normalize_tag_name(tag.name): tag for tag in tag_queryset(club)}
    return [by_name[normalize_tag_name(name)] for name in names]


def name_pattern_taken(club, pattern: str, *, exclude_id: int | None = None) -> bool:
    """True when the club has an enchantment (retired too) with this pattern, ignoring case."""
    rows = Enchantment.objects.filter(club=club, name_pattern__iexact=pattern.strip())
    if exclude_id is not None:
        rows = rows.exclude(pk=exclude_id)
    return rows.exists()


def _clean_name_pattern(value) -> str:
    pattern = _clean_text("name_pattern", value, max_len=MAX_NAME)
    if not pattern:
        _fail("name_pattern", "name_pattern is required.")
    if pattern.count("{base}") != 1:
        _fail("name_pattern", "The pattern must contain {base} exactly once.")
    return pattern


def _clean_flat_cp(value) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        _fail("flat_cp", "flat_cp must be a whole number of copper.")
    if value < 0 or value > MAX_INT:
        _fail("flat_cp", f"flat_cp must be between 0 and {MAX_INT} copper.")
    return value


def _clean_rarity(value) -> str:
    if not isinstance(value, str):
        _fail("rarity", "rarity must be a string.")
    value = value.strip()
    if value and value not in RARITY_VALUES:
        allowed = ", ".join(RARITY_VALUES)
        _fail("rarity", f"rarity must be blank or one of: {allowed}.")
    return value


def _clean_choices(value) -> list[str]:
    if not isinstance(value, list) or any(not isinstance(c, str) or not c.strip() for c in value):
        _fail("choices", "choices must be a list of non-blank strings.")
    cleaned = [c.strip() for c in value]
    if len({c.lower() for c in cleaned}) != len(cleaned):
        _fail("choices", "choices must be unique, ignoring case.")
    for choice in cleaned:
        if len(choice) > MAX_NAME:
            _fail("choices", f"Each choice must be at most {MAX_NAME} characters.")
    return cleaned


def validate_enchantment_fields(club, raw: dict, *, partial: bool = False) -> dict:
    """Validate the enchantment fields in ``raw`` and return the cleaned values.

    Only keys in ``ENCHANTMENT_FIELDS`` are read; the kind refuses unknown keys.
    With ``partial=False`` every field is returned (defaults fill the gaps) and
    ``name_pattern`` is required. With ``partial=True`` only the given keys are
    checked and returned.
    """
    if not isinstance(raw, dict):
        raise ChangeInvalid("payload must be an object")
    cleaned: dict = {}
    if "name_pattern" in raw:
        cleaned["name_pattern"] = _clean_name_pattern(raw["name_pattern"])
    elif not partial:
        _fail("name_pattern", "name_pattern is required.")
    if "flat_cp" in raw:
        cleaned["flat_cp"] = _clean_flat_cp(raw["flat_cp"])
    if "rarity" in raw:
        cleaned["rarity"] = _clean_rarity(raw["rarity"])
    for field in TEXT_FIELDS:
        if field in raw:
            cleaned[field] = _clean_text(field, raw[field])
    for field in TAG_FIELDS:
        if field in raw:
            cleaned[field] = resolve_tag_names(club, raw[field], field)
    for field in BOOL_FIELDS:
        if field in raw:
            if not isinstance(raw[field], bool):
                _fail(field, f"{field} must be true or false.")
            cleaned[field] = raw[field]
    if "choice_label" in raw:
        cleaned["choice_label"] = _clean_text("choice_label", raw["choice_label"], max_len=100)
    if "choices" in raw:
        cleaned["choices"] = _clean_choices(raw["choices"])

    if not partial:
        for field, default in DEFAULTS.items():
            cleaned.setdefault(field, list(default) if isinstance(default, list) else default)
    if "choices" in cleaned and "choice_label" in cleaned:
        if cleaned["choices"] and not cleaned["choice_label"]:
            _fail("choice_label", "A choice label is required when choices are set.")
    return {field: cleaned[field] for field in ENCHANTMENT_FIELDS if field in cleaned}


def comparable_state(state) -> dict:
    """A stored snapshot without the retired ``traits`` key, for stale checks."""
    return {key: value for key, value in (state or {}).items() if key != "traits"}


def stale_key(state) -> dict:
    """``comparable_state`` with tag names lower-cased, for case-blind stale checks."""
    key = comparable_state(state)
    for field in TAG_FIELDS:
        if field in key:
            key[field] = sorted(normalize_tag_name(str(n)) for n in key[field] or [])
    return key


def convert_legacy_enchantment_traits(club, raw, current=None):
    """Turn a legacy ``traits`` key into tags and description text.

    No ``traits`` key: ``raw`` comes back unchanged. Names that match a
    non-retired club tag join ``tags_added`` (the payload list, else the
    ``current`` state's list). Every other name and every extra goes to the
    description. No tag is created and no text is lost.
    """
    if not isinstance(raw, dict) or "traits" not in raw:
        return raw
    from items.trait_conversion import append_to_description, split_traits

    raw = dict(raw)
    value = raw.pop("traits")
    if not isinstance(value, str):
        _fail("traits", "traits must be a string.")
    names, extras = split_traits(value)
    current = current or {}
    known = {normalize_tag_name(tag.name): tag.name for tag in tag_queryset(club)}
    if isinstance(raw.get("tags_added"), list):
        base = list(raw["tags_added"])
    else:
        base = list(current.get("tags_added") or [])
    present = {normalize_tag_name(n) for n in base if isinstance(n, str)}
    added = False
    leftovers = []
    for name in names:
        canonical = known.get(normalize_tag_name(name))
        if canonical is None:
            leftovers.append(name)
        elif normalize_tag_name(canonical) not in present:
            present.add(normalize_tag_name(canonical))
            base.append(canonical)
            added = True
    leftovers.extend(extras)
    if added:
        raw["tags_added"] = base
    text = raw["description"] if "description" in raw else current.get("description", "")
    if isinstance(text, str):
        lines = {line.strip() for line in text.splitlines()}
        leftovers = [x for x in leftovers if x.strip() not in lines]
        if leftovers:
            raw["description"] = append_to_description(text, leftovers)
    return raw


def enchantment_state(enchantment) -> dict:
    """Snapshot of an enchantment for stale checks. Tags are sorted names."""
    state = {"id": enchantment.pk, "retired": enchantment.retired}
    for field in ENCHANTMENT_FIELDS:
        if field in TAG_FIELDS:
            state[field] = sorted(getattr(enchantment, field).values_list("name", flat=True))
        elif field == "choices":
            state[field] = list(enchantment.choices or [])
        else:
            state[field] = getattr(enchantment, field)
    return state


def _format_field(field: str, value) -> str:
    if field == "flat_cp":
        return format_coins(value) if value else "—"
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, list):
        return fmt_value(", ".join(str(v) for v in value))
    return fmt_value(value)


def enchantment_diff_rows(before: dict | None, after: dict | None) -> list[DiffRow]:
    """One row per field, in a fixed order. A missing side shows as a dash."""
    before = before or {}
    after = after or {}
    rows = []
    for field in ENCHANTMENT_FIELDS:
        old = _format_field(field, before[field]) if field in before else "—"
        new = _format_field(field, after[field]) if field in after else "—"
        rows.append(DiffRow(FIELD_LABELS[field], old, new))
    return rows


def serialize_enchantment(enchantment, can_see_gm: bool) -> dict:
    """Read shape of an enchantment. ``gm_details`` is dropped unless the caller sees GM text."""
    data = enchantment_state(enchantment)
    data["flat_formatted"] = format_coins(enchantment.flat_cp)
    if not can_see_gm:
        data.pop("gm_details", None)
    return data


def enchanting_error_to_invalid(exc: EnchantingError) -> ChangeInvalid:
    """Map an enchanting service refusal to ``ChangeInvalid`` with the service's message."""
    return ChangeInvalid(str(exc))
