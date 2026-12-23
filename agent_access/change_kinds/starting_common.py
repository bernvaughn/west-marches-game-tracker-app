"""Shared helpers for starting equipment change kinds.

This module contains the contract shared by all starting equipment proposals.
No model changes. No migrations.
"""

from dataclasses import dataclass
from typing import Any

from django.db import transaction

from agent_access.change_kinds.base import ChangeInvalid, ChangeNotUndoable
from agent_access.change_kinds.bundle import TEMP_ID_RE
from agent_access.mcp.limits import MAX_INT, MAX_STARTING_LINES
from character_options.models import (
    Background,
    CharacterClass,
)
from items.models import Item
from ledger.coins import format_coins
from starting_equipment.magic import active_template
from starting_equipment.models import (
    StartingEquipmentBackgroundEntry,
    StartingEquipmentBackgroundLine,
    StartingEquipmentClassEntry,
    StartingEquipmentClassLine,
    StartingEquipmentTemplate,
)

MIN_GOLD_OPTION_CP = 1

# --- Template resolution --------------------------------------------------------


def resolve_template(club, name: str | None) -> dict[str, Any]:
    """Resolve a template by name or return the active template.

    Args:
        club: The club to search in.
        name: Template name (case-insensitive). Blank or None means active.

    Returns:
        Dict with: template (StartingEquipmentTemplate), template_id,
        template_name, active_template_id.

    Raises:
        ChangeInvalid: If no template found or no active template when name not given.
    """
    if name is None or not name.strip():
        # Use active template
        active = active_template(club)
        if active is None:
            names = list(
                StartingEquipmentTemplate.objects.for_club(club)
                .order_by("name")
                .values_list("name", flat=True)
            )
            if names:
                msg = (
                    "This club has no active starting equipment template. "
                    f"Name one of: {', '.join(names)}."
                )
            else:
                msg = "This club has no starting equipment templates. Create one first."
            raise ChangeInvalid(msg)
        return {
            "template": active,
            "template_id": active.pk,
            "template_name": active.name,
            "active_template_id": active.pk,
        }

    # Look up by name (case-insensitive, club-scoped)
    tpl = StartingEquipmentTemplate.objects.for_club(club).filter(name__iexact=name.strip()).first()
    if tpl is None:
        names = list(
            StartingEquipmentTemplate.objects.for_club(club)
            .order_by("name")
            .values_list("name", flat=True)
        )
        msg = f'Unknown starting equipment template "{name}". '
        if names:
            msg += f"Available: {', '.join(names)}."
        else:
            msg += "This club has no templates."
        raise ChangeInvalid(msg)

    active = active_template(club)
    return {
        "template": tpl,
        "template_id": tpl.pk,
        "template_name": tpl.name,
        "active_template_id": active.pk if active else None,
    }


def template_for_apply(club, payload: dict) -> StartingEquipmentTemplate:
    """Load the template by template_id from payload for apply/snapshot.

    Args:
        club: The club.
        payload: Must contain template_id.

    Returns:
        The StartingEquipmentTemplate.

    Raises:
        ChangeInvalid: If template_id missing or template no longer exists.
    """
    template_id = payload.get("template_id")
    if template_id is None:
        raise ChangeInvalid("template_id is required in payload")

    tpl = StartingEquipmentTemplate.objects.for_club(club).filter(pk=template_id).first()
    if tpl is None:
        tpl_name = payload.get("template_name", f"id={template_id}")
        raise ChangeInvalid(f'The template "{tpl_name}" no longer exists.')
    return tpl


# --- Band helpers ---------------------------------------------------------------


def is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def band_label(min_level, max_level, fallback: str) -> str:
    if is_int(min_level) and is_int(max_level):
        return f"Levels {min_level}-{max_level}"
    return fallback


def resolve_band_template(club, raw: dict):
    """Resolve the proposal template from `template` or `template_id`.

    A `template` value is matched by name first (case-insensitive), then by id
    when the value is all digits, so the remove router can pass an int id.
    Returns (template, active_template_id). A given `active_template_id` is
    kept so the review page can still report an active-template change after an
    admin edit round trip.
    """
    template_id = raw.get("template_id")
    if template_id is not None:
        if not is_int(template_id):
            raise ChangeInvalid("template_id must be a whole number.")
        template = StartingEquipmentTemplate.objects.for_club(club).filter(pk=template_id).first()
        if template is None:
            raise ChangeInvalid(
                f"Unknown starting equipment template id {template_id} in this club."
            )
    else:
        value = raw.get("template")
        if value is None or (isinstance(value, str) and not value.strip()):
            resolved = resolve_template(club, "")
            template = resolved["template"]
        else:
            if isinstance(value, bool) or not isinstance(value, (str, int)):
                raise ChangeInvalid("template must be a template name or id.")
            text = str(value).strip()
            template = (
                StartingEquipmentTemplate.objects.for_club(club).filter(name__iexact=text).first()
            )
            if template is None and text.isdigit():
                template = (
                    StartingEquipmentTemplate.objects.for_club(club).filter(pk=int(text)).first()
                )
            if template is None:
                # Raises the shared unknown-template message that lists names.
                resolve_template(club, text)

    given_active = raw.get("active_template_id")
    if given_active is not None:
        if not is_int(given_active):
            raise ChangeInvalid("active_template_id must be a whole number.")
        active_id = given_active
    elif "active_template_id" in raw:
        active_id = None
    else:
        active = active_template(club)
        active_id = active.pk if active else None

    return template, active_id


def template_for_undo(change) -> StartingEquipmentTemplate:
    """Return the template a change targets, or raise ChangeNotUndoable if it is gone."""
    payload = change.effective_payload or {}
    template_id = payload.get("template_id")
    template = (
        StartingEquipmentTemplate.objects.for_club(change.club).filter(pk=template_id).first()
        if is_int(template_id)
        else None
    )
    if template is None:
        name = payload.get("template_name") or f"id={template_id}"
        raise ChangeNotUndoable(f'The template "{name}" no longer exists.')
    return template


# --- Class and background lookup ------------------------------------------------


def lookup_class(club, name: str) -> CharacterClass:
    """Look up an active CharacterClass by name (case-insensitive).

    Args:
        club: The club.
        name: Class name.

    Returns:
        The CharacterClass.

    Raises:
        ChangeInvalid: If not found or inactive.
    """
    cls = CharacterClass.objects.filter(
        club=club, name__iexact=name.strip(), is_active=True
    ).first()
    if cls is None:
        raise ChangeInvalid(
            f'There is no active class "{name}" in this club. '
            "Add it first on the Character options page."
        )
    return cls


def lookup_background(club, name: str) -> Background:
    """Look up an active Background by name (case-insensitive).

    Args:
        club: The club.
        name: Background name.

    Returns:
        The Background.

    Raises:
        ChangeInvalid: If not found or inactive.
    """
    bg = Background.objects.filter(club=club, name__iexact=name.strip(), is_active=True).first()
    if bg is None:
        raise ChangeInvalid(
            f'There is no active background "{name}" in this club. '
            "Add it first on the Character options page."
        )
    return bg


# --- Line validation ------------------------------------------------------------


MAX_LINE_QUANTITY = 99
MAX_CHOICE_GROUP = 50
MAX_CHOICE_OPTION = 50


def validate_lines(club, lines: list[dict], *, allow_refs: bool = True) -> list[dict]:
    """Validate starting equipment lines.

    Args:
        club: The club.
        lines: List of line dicts. Each must have exactly one of item_id (int)
            or item_ref (str matching TEMP_ID_RE). quantity 1-99. Optional
            choice_group (str, max 50 chars, blank means fixed), choice_option
            (str, max 50 chars, only with a choice_group) and coins_cp (int,
            0 to MAX_INT).
        allow_refs: Whether to allow item_ref (for bundle children).

    Returns:
        Cleaned list of line dicts with keys: item_id | item_ref, quantity, and choice_group,
        choice_option, coins_cp when set.

    Raises:
        ChangeInvalid: On any validation failure.
    """
    if not isinstance(lines, list):
        raise ChangeInvalid("lines must be a list")
    if not lines:
        raise ChangeInvalid("At least one line is required")
    if len(lines) > MAX_STARTING_LINES:
        raise ChangeInvalid(f"At most {MAX_STARTING_LINES} lines allowed per proposal")

    # Collect item_ids for batch lookup. Only real ints go into the query;
    # non-integer values are refused per-line below before any lookup.
    item_ids = [
        line["item_id"]
        for line in lines
        if isinstance(line.get("item_id"), int) and not isinstance(line["item_id"], bool)
    ]
    if item_ids:
        items = Item.objects.for_club(club).filter(pk__in=item_ids)
        item_map = {item.pk: item for item in items}

    # choice_group -> set of (choice_option, ("id", pk) / ("ref", ref))
    seen_groups: dict[str, set[tuple]] = {}
    cleaned = []

    for idx, line in enumerate(lines):
        if not isinstance(line, dict):
            raise ChangeInvalid(f"Line {idx}: must be an object")

        # Exactly one of item_id or item_ref
        has_id = "item_id" in line and line["item_id"] is not None
        has_ref = allow_refs and "item_ref" in line and line["item_ref"] is not None
        if has_id and has_ref:
            raise ChangeInvalid(f"Line {idx}: both item_id and item_ref provided. Use exactly one.")
        if not has_id and not has_ref:
            raise ChangeInvalid(f"Line {idx}: requires item_id or item_ref")

        # quantity: int, 1-99 (bool is not int in Python but we check explicitly)
        qty = line.get("quantity")
        if not isinstance(qty, int) or isinstance(qty, bool):
            raise ChangeInvalid(f"Line {idx}: quantity must be an integer")
        if qty < 1 or qty > MAX_LINE_QUANTITY:
            raise ChangeInvalid(f"Line {idx}: quantity must be between 1 and {MAX_LINE_QUANTITY}")

        # choice_group: optional string, max 50 chars; null counts as blank
        choice_group = line.get("choice_group")
        if choice_group is None:
            choice_group = ""
        if not isinstance(choice_group, str):
            raise ChangeInvalid(f"Line {idx}: choice_group must be a string")
        choice_group = choice_group.strip()
        if len(choice_group) > MAX_CHOICE_GROUP:
            raise ChangeInvalid(
                f"Line {idx}: choice_group must be at most {MAX_CHOICE_GROUP} characters"
            )

        # choice_option: optional string, max 50 chars, only on a choice line
        choice_option = line.get("choice_option")
        if choice_option is None:
            choice_option = ""
        if not isinstance(choice_option, str):
            raise ChangeInvalid(f"Line {idx}: choice_option must be a string")
        choice_option = choice_option.strip()
        if len(choice_option) > MAX_CHOICE_OPTION:
            raise ChangeInvalid(
                f"Line {idx}: choice_option must be at most {MAX_CHOICE_OPTION} characters"
            )
        if choice_option and not choice_group:
            raise ChangeInvalid(f"Line {idx}: choice_option needs a choice_group")

        # coins_cp: optional whole number of copper, 0 or more
        line_coins = line.get("coins_cp")
        if line_coins is None:
            line_coins = 0
        if not is_int(line_coins):
            raise ChangeInvalid(f"Line {idx}: coins_cp must be an integer")
        if line_coins < 0 or line_coins > MAX_INT:
            raise ChangeInvalid(f"Line {idx}: coins_cp must be between 0 and {MAX_INT}")

        # item_id validation (int check happens before any DB lookup)
        if has_id:
            item_id = line["item_id"]
            if not isinstance(item_id, int) or isinstance(item_id, bool):
                raise ChangeInvalid(f"Line {idx}: item_id must be an integer")
            if item_id not in item_map:
                raise ChangeInvalid(f"Line {idx}: unknown item id {item_id}")
            if item_map[item_id].retired:
                raise ChangeInvalid(f"Line {idx}: item {item_map[item_id].name} is retired")

        # item_ref validation
        if has_ref:
            item_ref = line["item_ref"]
            if not isinstance(item_ref, str) or not TEMP_ID_RE.match(item_ref):
                raise ChangeInvalid(f"Line {idx}: item_ref must match ^\\$[a-z][a-z0-9_]{{0,38}}$")

        # choice_group rules: count and dedupe over item_id AND item_ref lines
        if choice_group:
            if has_id:
                line_key = ("id", line["item_id"])
            else:
                line_key = ("ref", line["item_ref"])
            group_items = seen_groups.setdefault(choice_group, set())
            dup_key = (choice_option, line_key)
            if dup_key in group_items:
                where = (
                    f"option '{choice_option}' of choice group" if choice_option else "choice group"
                )
                raise ChangeInvalid(f"Line {idx}: item appears twice in {where} '{choice_group}'")
            group_items.add(dup_key)

        cleaned_line = {"quantity": qty}
        if has_id:
            cleaned_line["item_id"] = line["item_id"]
        else:
            cleaned_line["item_ref"] = line["item_ref"]
        if choice_group:
            cleaned_line["choice_group"] = choice_group
        if choice_option:
            cleaned_line["choice_option"] = choice_option
        if line_coins:
            cleaned_line["coins_cp"] = line_coins
        cleaned.append(cleaned_line)

    # Verify each choice group has 2+ options. A line with no option is an option itself.
    for group_name in seen_groups:
        group_lines = [line for line in cleaned if line.get("choice_group") == group_name]
        if len(group_lines) < 2:
            raise ChangeInvalid(
                f"Choice group '{group_name}' needs at least 2 lines (has {len(group_lines)})"
            )
        named = {line["choice_option"] for line in group_lines if line.get("choice_option")}
        count = len(named) + sum(1 for line in group_lines if not line.get("choice_option"))
        if count < 2:
            raise ChangeInvalid(
                f"Choice group '{group_name}' needs at least 2 options (has {count})"
            )

    return cleaned


def is_choice(line: dict) -> bool:
    """Return True if line has a choice_group."""
    return bool(line.get("choice_group"))


# --- Entry snapshot / equality / restore ----------------------------------------


@dataclass(frozen=True)
class EntrySpec:
    """Spec for generic entry operations."""

    entry_model: Any
    line_model: Any
    fk_name: str  # 'class_entry' or 'background_entry'
    name_field: str  # 'class_option' or 'background_option'


CLASS_SPEC = EntrySpec(
    entry_model=StartingEquipmentClassEntry,
    line_model=StartingEquipmentClassLine,
    fk_name="class_entry",
    name_field="class_option",
)

BACKGROUND_SPEC = EntrySpec(
    entry_model=StartingEquipmentBackgroundEntry,
    line_model=StartingEquipmentBackgroundLine,
    fk_name="background_entry",
    name_field="background_option",
)


def entry_snapshot(entry, spec: EntrySpec) -> dict:
    """Snapshot an entry (class or background) for comparison.

    Returns dict with: min_level, max_level, coins_cp, name (class/background name),
    lines: ordered list of {item_id, quantity, choice_group, choice_option, coins_cp}.
    """
    name_obj = getattr(entry, spec.name_field)
    name = name_obj.name if name_obj else ""

    lines = []
    for line in entry.lines.select_related("item").order_by("choice_group", "id"):
        lines.append(
            {
                "item_id": line.item_id,
                "quantity": line.quantity,
                "choice_group": line.choice_group,
                "choice_option": line.choice_option,
                "coins_cp": line.coins_cp,
            }
        )

    data = {
        "name": name,
        "coins_cp": entry.coins_cp,
        "lines": lines,
    }
    if spec == CLASS_SPEC:
        data["min_level"] = entry.min_level
        data["max_level"] = entry.max_level
    if entry.gold_option_cp is not None:
        data["gold_option_cp"] = entry.gold_option_cp
    return data


def entries_equal(a: dict, b: dict) -> bool:
    """Compare two entry snapshots (ignoring line order)."""
    if a.get("name") != b.get("name"):
        return False
    if a.get("coins_cp") != b.get("coins_cp"):
        return False
    if a.get("min_level") != b.get("min_level"):
        return False
    if a.get("max_level") != b.get("max_level"):
        return False
    if a.get("gold_option_cp") != b.get("gold_option_cp"):
        return False

    # Compare lines as sorted lists. Snapshots stored before the option and
    # line coins existed lack those keys; default them.
    def norm(lines):
        out = [
            {
                "item_id": x.get("item_id", 0),
                "quantity": x.get("quantity"),
                "choice_group": x.get("choice_group", ""),
                "choice_option": x.get("choice_option", ""),
                "coins_cp": x.get("coins_cp", 0),
            }
            for x in lines
        ]
        return sorted(
            out,
            key=lambda x: (
                x["choice_group"],
                x["choice_option"],
                x["item_id"] or 0,
                x["quantity"] or 0,
                x["coins_cp"],
            ),
        )

    return norm(a.get("lines", [])) == norm(b.get("lines", []))


def restore_entry(template, spec: EntrySpec, snap: dict, entry=None):
    """Restore or create an entry from a snapshot.

    Args:
        template: The StartingEquipmentTemplate.
        spec: CLASS_SPEC or BACKGROUND_SPEC.
        snap: Snapshot from entry_snapshot.
        entry: Existing entry to update, or None to create.

    Returns:
        The created/updated entry.
    """
    with transaction.atomic():
        if entry is None:
            # Create new entry
            create_kwargs = {
                "template": template,
                spec.name_field + "_id": _get_option_id(
                    template.club, spec.name_field, snap["name"]
                ),
                "coins_cp": snap["coins_cp"],
                "gold_option_cp": snap.get("gold_option_cp"),
            }
            if spec == CLASS_SPEC:
                create_kwargs["min_level"] = snap["min_level"]
                create_kwargs["max_level"] = snap["max_level"]
            entry = spec.entry_model.objects.create(**create_kwargs)
        else:
            # Update existing entry
            entry.coins_cp = snap["coins_cp"]
            entry.gold_option_cp = snap.get("gold_option_cp")
            if spec == CLASS_SPEC:
                entry.min_level = snap["min_level"]
                entry.max_level = snap["max_level"]
            entry.save(update_fields=_entry_update_fields(spec))

        # Replace lines
        entry.lines.all().delete()
        for line_data in snap.get("lines", []):
            choice_group = line_data.get("choice_group", "")
            spec.line_model.objects.create(
                **{spec.fk_name: entry},
                item_id=line_data["item_id"],
                quantity=line_data["quantity"],
                is_choice=bool(choice_group),
                choice_group=choice_group,
                choice_option=line_data.get("choice_option", ""),
                coins_cp=line_data.get("coins_cp", 0),
            )
    return entry


def _get_option_id(club, name_field: str, name: str) -> int:
    """Get the ID of a CharacterClass or Background by name (case-insensitive)."""
    if name_field == "class_option":
        return CharacterClass.objects.get(club=club, name__iexact=name, is_active=True).pk
    else:
        return Background.objects.get(club=club, name__iexact=name, is_active=True).pk


def _entry_update_fields(spec: EntrySpec) -> list[str]:
    if spec == CLASS_SPEC:
        return ["coins_cp", "gold_option_cp", "min_level", "max_level"]
    return ["coins_cp", "gold_option_cp"]


# --- Gold instead of the kit ----------------------------------------------------


def clean_gold_option(raw: dict, cleaned: dict) -> None:
    """Copy `gold_option_cp` from raw to cleaned when the agent gave the key.

    A missing key means "keep the entry's amount". An explicit null (or a blank
    string from the admin edit form) clears it. Otherwise it is a whole number
    of copper from 1 to MAX_INT.
    """
    if "gold_option_cp" not in raw:
        return
    value = raw["gold_option_cp"]
    if isinstance(value, str):
        text = value.strip()
        value = None if not text else int(text) if text.isdigit() else value
    if value is not None and (not is_int(value) or value < MIN_GOLD_OPTION_CP or value > MAX_INT):
        raise ChangeInvalid(
            "gold_option_cp must be a whole number of copper between "
            f"{MIN_GOLD_OPTION_CP} and {MAX_INT}, or null to offer only the kit."
        )
    cleaned["gold_option_cp"] = value


def resolve_gold_option(payload: dict, current: int | None) -> int | None:
    """The amount after a change: the payload's when the key is present, else current."""
    if "gold_option_cp" in payload:
        return payload["gold_option_cp"]
    return current


def gold_text(cp) -> str:
    return "—" if cp is None else format_cp(cp)


# --- Level band grouping --------------------------------------------------------


@dataclass(frozen=True)
class Band:
    """A band of consecutive levels with equal coins and bag."""

    min_level: int
    max_level: int
    coins_cp: int
    coin_bag_id: int | None


def group_level_bands(rows: list[dict]) -> list[Band]:
    """Group StartingEquipmentLevelCoins rows into bands.

    Args:
        rows: List of dicts or model instances with keys/attrs: level, coins_cp,
            coin_bag_id (or coin_bag). Any order.

    Returns:
        List of Band objects, sorted by min_level. Consecutive levels with equal
        coins_cp and coin_bag_id are grouped. A gap or a value change starts a new band.
    """
    if not rows:
        return []

    # Normalize to list of (level, coins_cp, coin_bag_id)
    normalized = []
    for row in rows:
        if hasattr(row, "level"):  # model instance
            level = row.level
            coins_cp = row.coins_cp
            coin_bag_id = row.coin_bag_id
        else:  # dict
            level = row["level"]
            coins_cp = row["coins_cp"]
            coin_bag_id = row.get("coin_bag_id") or row.get("coin_bag")
        normalized.append((level, coins_cp, coin_bag_id))

    # Sort by level
    normalized.sort(key=lambda x: x[0])

    bands = []
    current_min = current_max = normalized[0][0]
    current_coins = normalized[0][1]
    current_bag = normalized[0][2]

    for level, coins_cp, coin_bag_id in normalized[1:]:
        # Check if consecutive and same values
        if level == current_max + 1 and coins_cp == current_coins and coin_bag_id == current_bag:
            current_max = level
        else:
            # Close current band, start new
            bands.append(Band(current_min, current_max, current_coins, current_bag))
            current_min = current_max = level
            current_coins = coins_cp
            current_bag = coin_bag_id

    bands.append(Band(current_min, current_max, current_coins, current_bag))
    return bands


# --- Coin formatter -------------------------------------------------------------


def format_cp(cp: int) -> str:
    """Format copper as 'X cp (Y gp Z sp)' or plain 'X cp'.

    The bracketed breakdown is skipped when it repeats the raw value.

    Examples:
        0 -> "0 cp"
        1 -> "1 cp"
        50 -> "50 cp (5 sp)"
        500 -> "500 cp (5 gp)"
        1550 -> "1,550 cp (15 gp 5 sp)"
        100000 -> "100,000 cp (1,000 gp)"
    """
    if cp == 0:
        return "0 cp"
    if cp < 0:
        return f"-{format_cp(-cp)}"

    # Use ledger.coins.format_coins for the gp/sp/cp breakdown
    raw = f"{cp:,} cp"
    formatted = format_coins(cp)
    if formatted == raw:
        return raw
    return f"{raw} ({formatted})"


# --- Review template context ----------------------------------------------------


def _build_block(
    template,
    entries,
    lines_by_entry,
    heading: str,
    coins_text: str,
    note: str = "",
    gold_text: str = "",
) -> dict:
    """Build a block dict for the review template."""
    lines_out = []
    for line in lines_by_entry:
        item = line.item
        lines_out.append(
            {
                "item": item,
                "quantity": line.quantity,
                "choice_group": line.choice_group,
                "is_choice": line.is_choice,
                "choice_option": line.choice_option,
                "coins_text": format_cp(line.coins_cp) if line.coins_cp else "",
            }
        )
    return {
        "heading": heading,
        "coins_text": coins_text,
        "lines": lines_out,
        "note": note,
        "gold_text": gold_text,
    }


def _entry_gold_text(entry) -> str:
    cp = entry.gold_option_cp
    return "" if cp is None else format_cp(cp)


def review_context(change, before_entries, after_entries) -> dict:
    """Build context for the starting_equipment review template.

    Args:
        change: The ProposedChange.
        before_entries: List of (entry, lines_queryset) tuples for before state.
        after_entries: List of (entry, lines_queryset) tuples for after state (from payload).

    Returns:
        Context dict for the template.
    """
    payload = change.effective_payload or {}
    template_id = payload.get("template_id")
    active_template_id = payload.get("active_template_id")

    # Check if stored template is active now
    current_active = active_template(change.club)
    current_active_id = current_active.pk if current_active else None

    not_active = template_id != current_active_id
    active_changed = (
        active_template_id is not None
        and current_active_id is not None
        and active_template_id != current_active_id
    )

    # Build before blocks
    before_blocks = []
    for entry, lines in before_entries:
        if entry is None:
            continue
        name = getattr(
            entry,
            CLASS_SPEC.name_field if hasattr(entry, "class_option") else BACKGROUND_SPEC.name_field,
        ).name
        coins_text = format_cp(entry.coins_cp)
        if hasattr(entry, "min_level"):
            note = f"Levels {entry.min_level}-{entry.max_level}"
        else:
            note = ""
        before_blocks.append(
            _build_block(None, [entry], lines, name, coins_text, note, _entry_gold_text(entry))
        )

    # Build after blocks
    after_blocks = []
    for entry, lines in after_entries:
        if entry is None:
            continue
        name = getattr(
            entry,
            CLASS_SPEC.name_field if hasattr(entry, "class_option") else BACKGROUND_SPEC.name_field,
        ).name
        coins_text = format_cp(entry.coins_cp)
        if hasattr(entry, "min_level"):
            note = f"Levels {entry.min_level}-{entry.max_level}"
        else:
            note = ""
        after_blocks.append(
            _build_block(None, [entry], lines, name, coins_text, note, _entry_gold_text(entry))
        )

    return {
        "change": change,
        "payload": payload,
        "before_blocks": before_blocks,
        "after_blocks": after_blocks,
        "not_active": not_active,
        "active_changed": active_changed,
    }
