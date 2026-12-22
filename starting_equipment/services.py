"""Services for starting equipment application."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from django.db import transaction

from core.request_memo import request_memo
from ledger.models import LedgerEntry, LedgerLine
from ledger.services import record as ledger_record
from player_characters import life
from player_characters.models import Character

if TYPE_CHECKING:
    from accounts.models import User
    from items.models import Item
    from starting_equipment.models import StartingEquipmentTemplate


class StartingEquipmentError(Exception):
    """Base exception for starting equipment service errors."""


class AlreadyClaimed(StartingEquipmentError):
    """Raised when starting equipment has already been claimed for a character."""


class InvalidChoices(StartingEquipmentError):
    """Raised when the player's choice picks are missing or invalid."""


class CharacterCannotClaim(StartingEquipmentError):
    """Raised when a dead or archived character cannot claim starting equipment."""

    pass


@dataclass(frozen=True)
class Reason:
    """A plain-language explanation of why some gear was not granted."""

    code: str
    message: str


@dataclass(frozen=True)
class ChoiceOption:
    """One selectable option within a starting equipment choice group.

    An option bundles one or more choice lines that share the same
    ``choice_group`` and non-blank ``choice_option`` (or that each have a
    blank ``choice_option`` and stand alone). ``line_id`` is the option id
    (the lowest line id of its lines).
    """

    line_id: int
    item: "Item"
    quantity: int
    lines: tuple  # each element is (item, quantity)
    coins_cp: int


@dataclass(frozen=True)
class ChoiceGroup:
    """One 'X or Y' choice group the player must pick exactly one option from."""

    key: str
    source: str
    slug: str
    label: str
    options: list[ChoiceOption]


@dataclass(frozen=True)
class StartingEquipmentResult:
    """Outcome of applying starting equipment to a character."""

    entry: "LedgerEntry | None"
    reasons: list[Reason]

    @property
    def granted(self) -> bool:
        """True if at least one item or coin line was granted."""
        return self.entry is not None


# ---------------------------------------------------------------------------
# Memoised read loaders (one load per template or entry per request)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _TemplateEntries:
    """The class and background entries of one template, as read-only tuples."""

    class_entries: tuple
    background_entries: tuple


@request_memo(lambda template: ("_template_entries", template.pk))
def _template_entries(template: "StartingEquipmentTemplate") -> _TemplateEntries:
    return _TemplateEntries(
        class_entries=tuple(template.class_entries.all()),
        background_entries=tuple(template.background_entries.all()),
    )


@request_memo(lambda template: ("_has_level_coins", template.pk))
def _has_level_coins(template: "StartingEquipmentTemplate") -> bool:
    return template.level_coins.exists()


@request_memo(lambda template, level: ("_level_coins_row", template.pk, level))
def _level_coins_row(template: "StartingEquipmentTemplate", level: int):
    return template.level_coins.filter(level=level).first()


@request_memo(lambda entry: ("_entry_lines", entry._meta.model_name, entry.pk))
def _entry_lines(entry) -> tuple:
    return tuple(entry.lines.select_related("item").order_by("id"))


def _character_template_key(name: str):
    def key(character, template):
        return (
            name,
            character.pk,
            character.club_id,
            character.level,
            character.class_option_id,
            character.background_option_id,
            character.char_class,
            character.background,
            getattr(template, "pk", None),
            getattr(template, "club_id", None),
        )

    return key


# ---------------------------------------------------------------------------
# Reason messages
# ---------------------------------------------------------------------------


def _has_grantable_lines(entry) -> bool:
    """True if the entry has a fixed line, or a choice line in a named group."""
    return any(not line.is_choice or line.choice_group for line in _entry_lines(entry))


@request_memo(_character_template_key("would_grant"))
def would_grant(
    character: "Character",
    template: "StartingEquipmentTemplate | None",
) -> bool:
    """
    Return True if applying starting equipment would grant any items or coins.

    Pure: no writes. Uses the same logic as `apply_starting_equipment` but
    only checks if anything would be granted.

    Args:
        character: The character to check.
        template: The starting equipment template (may be None).

    Returns:
        True if at least one item line or coin amount would be granted.
    """
    reasons = explain_starting_equipment(character, template)

    # No template or empty template: nothing to grant.
    if any(reason.code in ("no_template", "empty_template") for reason in reasons):
        return False

    character_level = character.level or 1
    class_entry, bg_entry = _matched_entries(character, template)

    if gold_options(character, template):
        return True

    # Check class equipment
    if class_entry:
        if class_entry.coins_cp > 0:
            return True
        # Check if any non-choice lines exist
        if _has_grantable_lines(class_entry):
            return True

    # Check background equipment
    if bg_entry is not None:
        if bg_entry.coins_cp > 0:
            return True
        if _has_grantable_lines(bg_entry):
            return True

    # Check level coins or coin bag
    if character_level > 1:
        level_row = _level_coins_row(template, character_level)
        if level_row and (level_row.coins_cp > 0 or level_row.coin_bag_id):
            return True

    return False


# ---------------------------------------------------------------------------
# Reason messages
# ---------------------------------------------------------------------------


def _no_template_message() -> str:
    return "No starting equipment template exists for this club. Ask a club admin to create one."


def _empty_template_message() -> str:
    return (
        "This starting equipment template has no class entries, background entries, "
        "or level coins or coin bags, so there is nothing to grant."
    )


def _class_missing_message() -> str:
    return (
        "No class is set on this character, so no class gear will be granted. "
        "Ask a club admin if you expected one."
    )


def _class_custom_message(character: "Character") -> str:
    return (
        f"No starting gear for class '{character.char_class}': "
        "it is a custom value. Ask a club admin to add it as a class."
    )


def _class_no_entry_message(character: "Character") -> str:
    return (
        f"No starting gear for class '{character.char_class}': "
        "this template has no entry for that class. Ask a club admin to add one."
    )


def _class_level_not_covered_message(character: "Character", level: int, ranges: list[str]) -> str:
    range_text = "; ".join(ranges)
    return (
        f"No starting gear for class '{character.char_class}' at level {level}: "
        f"this template covers {range_text}. "
        "Ask a club admin to add a level range that includes this level."
    )


def _background_missing_message() -> str:
    return (
        "No background is set on this character, so no background gear will be granted. "
        "Ask a club admin if you expected one."
    )


def _background_custom_message(character: "Character") -> str:
    return (
        f"No starting gear for background '{character.background}': "
        "it is a custom value. Ask a club admin to add it as a background."
    )


def _background_no_entry_message(character: "Character") -> str:
    return (
        f"No starting gear for background '{character.background}': "
        "this template has no entry for that background. "
        "Ask a club admin to add one."
    )


# ---------------------------------------------------------------------------
# Pure explanation (no writes)
# ---------------------------------------------------------------------------


def explain_starting_equipment(
    character: "Character",
    template: "StartingEquipmentTemplate | None",
) -> list[Reason]:
    """
    Return the list of reasons why starting equipment may not be granted.

    Pure: no writes. Reasons are additive - a granted entry can still carry
    reasons (for example class matched but background custom).

    Codes:
    - no_template: template is None or belongs to another club.
    - empty_template: template has no class entries, background entries or level coins or coin bags.
    - class_missing: class text blank and no class_option FK.
    - class_custom: class text set, class_option None.
    - class_no_entry: class_option set, template has no entry for it.
    - class_level_not_covered: entries exist for the record, none covers the level.
    - background_missing / background_custom / background_no_entry: same rules.

    Args:
        character: The character to explain equipment for.
        template: The starting equipment template, or None.

    Returns:
        List of Reason (code plus plain message), possibly empty.
    """
    reasons: list[Reason] = []

    # 0. Template missing or in another club.
    if template is None:
        reasons.append(Reason("no_template", _no_template_message()))
        return reasons
    if getattr(template, "club_id", None) != getattr(character, "club_id", None):
        reasons.append(Reason("no_template", _no_template_message()))
        return reasons

    # 1. Empty template short-circuits everything else.
    entries = _template_entries(template)
    if not (entries.class_entries or entries.background_entries or _has_level_coins(template)):
        reasons.append(Reason("empty_template", _empty_template_message()))
        return reasons

    character_level = character.level or 1

    # 2. Class.
    class_option_id = getattr(character, "class_option_id", None)
    class_text = (getattr(character, "char_class", "") or "").strip()
    if not class_text and class_option_id is None:
        reasons.append(Reason("class_missing", _class_missing_message()))
    elif class_text and class_option_id is None:
        reasons.append(Reason("class_custom", _class_custom_message(character)))
    else:
        # class_option is set: look for an entry covering the character's level.
        matching = [e for e in entries.class_entries if e.class_option_id == class_option_id]
        if not matching:
            reasons.append(Reason("class_no_entry", _class_no_entry_message(character)))
        else:
            covered = any(e.min_level <= character_level <= e.max_level for e in matching)
            if not covered:
                ranges = [
                    f"levels {e.min_level}-{e.max_level}"
                    for e in sorted(matching, key=lambda e: e.min_level)
                ]
                reasons.append(
                    Reason(
                        "class_level_not_covered",
                        _class_level_not_covered_message(character, character_level, ranges),
                    )
                )

    # 3. Background.
    background_option_id = getattr(character, "background_option_id", None)
    background_text = (getattr(character, "background", "") or "").strip()
    if not background_text and background_option_id is None:
        reasons.append(Reason("background_missing", _background_missing_message()))
    elif background_text and background_option_id is None:
        reasons.append(Reason("background_custom", _background_custom_message(character)))
    else:
        if background_option_id is not None and not any(
            e.background_option_id == background_option_id for e in entries.background_entries
        ):
            reasons.append(Reason("background_no_entry", _background_no_entry_message(character)))

    return reasons


# ---------------------------------------------------------------------------
# Choice groups (pure: no writes)
# ---------------------------------------------------------------------------


def _slug_label(slug: str) -> str:
    """Turn a choice_group slug into a readable label (gaming_set -> Gaming set)."""
    return slug.replace("_", " ").capitalize()


def _matched_entries(character: "Character", template: "StartingEquipmentTemplate"):
    """Return (class_entry, bg_entry) matched to the character's options/level.

    Pure: no writes. Either entry may be None when there is no match.
    """
    character_level = character.level or 1
    entries = _template_entries(template)
    class_entry = None
    if character.class_option_id is not None:
        class_entry = next(
            (
                e
                for e in entries.class_entries
                if e.class_option_id == character.class_option_id
                and e.min_level <= character_level <= e.max_level
            ),
            None,
        )
    bg_entry = None
    if character.background_option_id is not None:
        bg_entry = next(
            (
                e
                for e in entries.background_entries
                if e.background_option_id == character.background_option_id
            ),
            None,
        )
    return class_entry, bg_entry


def _choice_groups_for_lines(source: str, lines) -> list[ChoiceGroup]:
    """Group choice lines into options by choice_group and choice_option.

    Lines with the same ``choice_group`` and same non-blank ``choice_option``
    form one option. A line with a blank ``choice_option`` is an option by
    itself (keeps old data working). Options are ordered by lowest line id;
    the first option is the default. The option id is its lowest line id.
    """
    # Group lines into options: key is (choice_group, choice_option) when
    # choice_option is set, else ("standalone", line.id) so each blank-choice_option
    # line stands alone. The slug is always the choice_group.
    by_option: dict[tuple, list] = {}
    for line in lines:
        if not line.is_choice or not line.choice_group:
            continue
        if line.choice_option:
            key = (line.choice_group, line.choice_option)
        else:
            key = ("standalone", line.id)
        by_option.setdefault(key, []).append(line)

    groups: list[ChoiceGroup] = []
    for slug, option_lines_list in _group_options_by_slug(by_option).items():
        groups.append(
            ChoiceGroup(
                key=f"{source}:{slug}",
                source=source,
                slug=slug,
                label=f"{source.title()}: {_slug_label(slug)}",
                options=[_make_option(group_lines) for group_lines in option_lines_list],
            )
        )
    return groups


def _group_options_by_slug(
    by_option: dict[tuple, list],
) -> dict[str, list[list]]:
    """Group option-line lists by their choice_group slug, preserving lowest-id order."""
    result: dict[str, list[list]] = {}
    for key, group_lines in by_option.items():
        slug = key[0] if key[0] != "standalone" else group_lines[0].choice_group
        result.setdefault(slug, []).append(group_lines)
    # Sort options within each group by lowest line id.
    for _slug, option_lists in result.items():
        option_lists.sort(key=lambda grp: grp[0].id)
    return result


def _make_option(group_lines: list) -> ChoiceOption:
    """Build a ChoiceOption from a list of lines that share choice_group + choice_option."""
    first = group_lines[0]
    option_id = first.id
    total_coins = sum(line.coins_cp for line in group_lines)
    lines = tuple((line.item, line.quantity) for line in group_lines)
    return ChoiceOption(
        line_id=option_id,
        item=first.item,
        quantity=first.quantity,
        lines=lines,
        coins_cp=total_coins,
    )


def _choice_groups_for_entries(class_entry, bg_entry) -> list[ChoiceGroup]:
    """Return the choice groups for a class and/or background entry."""
    groups: list[ChoiceGroup] = []
    if class_entry is not None:
        groups.extend(_choice_groups_for_lines("class", _entry_lines(class_entry)))
    if bg_entry is not None:
        groups.extend(_choice_groups_for_lines("background", _entry_lines(bg_entry)))
    return groups


def get_choice_groups(
    character: "Character", template: "StartingEquipmentTemplate | None"
) -> list[ChoiceGroup]:
    """Return the choice groups a player must pick from for this character.

    Pure: no writes. Returns [] when the template is None, belongs to another
    club, or the matched entries have no choice groups.
    """
    if template is None:
        return []
    if getattr(template, "club_id", None) != getattr(character, "club_id", None):
        return []
    class_entry, bg_entry = _matched_entries(character, template)
    return _choice_groups_for_entries(class_entry, bg_entry)


def gold_options(
    character: "Character", template: "StartingEquipmentTemplate | None"
) -> dict[str, object]:
    """Return {"class"/"background": entry} for matched entries that offer gold instead of a kit.

    Pure: no writes.
    """
    if template is None or template.club_id != character.club_id:
        return {}
    class_entry, bg_entry = _matched_entries(character, template)
    return {
        source: entry
        for source, entry in (("class", class_entry), ("background", bg_entry))
        if entry is not None and entry.gold_option_cp is not None
    }


def needs_choices(character: "Character", template: "StartingEquipmentTemplate | None") -> bool:
    """True when the player has something to decide before gear is granted."""
    return bool(get_choice_groups(character, template) or gold_options(character, template))


# ---------------------------------------------------------------------------
# Apply (writes a ledger entry)
# ---------------------------------------------------------------------------


def _granted_lines(entry_lines, picks=None) -> tuple[list, int]:
    """Return the ledger lines a claim grants from one class/background entry,
    plus the coins from granted lines.

    Every fixed line (is_choice=False) is granted. For each non-empty
    choice_group:
    - when picks is given (slug -> option id / lowest line id), every line of
      the picked option is granted;
    - otherwise every line of the first option (by lowest line id) is granted.

    Choice lines with an empty choice_group are never granted.

    Lines in the same option share ``choice_group`` + ``choice_option`` (when
    ``choice_option`` is non-blank). A line with blank ``choice_option`` stands
    alone as its own option. The option id is the lowest line id of its lines.

    Args:
        entry_lines: The lines of one entry (class or background).
        picks: Optional mapping of choice_group slug to the chosen option id
            (lowest line id).

    Returns:
        Tuple of (list of LedgerLine to grant, sum of coins_cp from granted lines).
    """
    picks = picks or {}
    granted = []
    coins_from_lines = 0
    for line in entry_lines.select_related("item").order_by("id"):
        if not line.is_choice:
            granted.append(LedgerLine(item=line.item, quantity=line.quantity, coins=0))
            coins_from_lines += line.coins_cp
            continue
        if not line.choice_group:
            continue

    # Group choice lines into options: key is (choice_group, choice_option) when
    # choice_option is set, else ("standalone", line.id).
    option_map: dict[tuple, list] = {}
    for line in entry_lines.select_related("item").order_by("id"):
        if not line.is_choice or not line.choice_group:
            continue
        if line.choice_option:
            key = (line.choice_group, line.choice_option)
        else:
            key = ("standalone", line.id)
        option_map.setdefault(key, []).append(line)

    # Sort options within each group by lowest line id.
    by_group: dict[str, list[tuple]] = {}
    for key, group_lines in option_map.items():
        slug = key[0] if key[0] != "standalone" else group_lines[0].choice_group
        by_group.setdefault(slug, []).append(group_lines)
    for slug in by_group:
        by_group[slug].sort(key=lambda grp: grp[0].id)

    for group_slug, option_lists in by_group.items():
        option_ids = [grp[0].id for grp in option_lists]
        if picks:
            chosen_id = picks.get(group_slug)
            if chosen_id not in option_ids:
                continue
            target = next(grp for grp in option_lists if grp[0].id == chosen_id)
        else:
            target = option_lists[0]
        for line in target:
            granted.append(LedgerLine(item=line.item, quantity=line.quantity, coins=0))
            coins_from_lines += line.coins_cp

    return granted, coins_from_lines


def apply_starting_equipment(
    character: "Character",
    template: "StartingEquipmentTemplate | None",
    actor: "User | None",
    picks: dict[str, int] | None = None,
    take_gold: frozenset[str] = frozenset(),
) -> StartingEquipmentResult:
    """
    Apply starting equipment for a character.

    ``take_gold`` names the sources ("class", "background") where the player takes
    the entry's gold amount instead of its coins and items.

    Creates one ledger entry with all granted items, coins and the level
    coin bag. Returns a StartingEquipmentResult with the ledger entry (or
    None) and a list of reasons explaining why any gear was not granted.

    Choice groups: for each class/background entry, all non-choice lines are
    granted, plus exactly one picked line per non-empty choice_group.

    When ``picks`` is given it maps each group key ("class:<slug>" /
    "background:<slug>") to the chosen line id. Every group must have a valid
    pick (a line that belongs to that group's matched entry) or
    ``InvalidChoices`` is raised. When ``picks`` is None the first line (by id)
    of each group is granted, which keeps the previous default-pick behaviour.

    Args:
        character: The character to grant equipment to.
        template: The starting equipment template to use (may be None).
        actor: The user performing the grant (can be None).
        picks: Optional mapping of group key to chosen line id.

    Returns:
        StartingEquipmentResult with entry and reasons.
    """
    reasons = explain_starting_equipment(character, template)

    # No template or empty template: nothing to grant, no write.
    if any(reason.code in ("no_template", "empty_template") for reason in reasons):
        return StartingEquipmentResult(entry=None, reasons=reasons)

    # Validate picks against the current groups when they are provided.
    class_picks: dict[str, int] = {}
    bg_picks: dict[str, int] = {}
    offered = gold_options(character, template)
    if not take_gold <= offered.keys():
        raise InvalidChoices("This starting equipment has no gold option to take.")
    if picks is not None:
        class_entry, bg_entry = _matched_entries(character, template)
        groups = _choice_groups_for_entries(class_entry, bg_entry)
        group_by_key = {group.key: group for group in groups}
        for key, line_id in picks.items():
            group = group_by_key.get(key)
            if group is None or line_id not in {option.line_id for option in group.options}:
                raise InvalidChoices(
                    f"Invalid pick for group {key}: line {line_id} is not an option."
                )
        for group in groups:
            if group.source not in take_gold and group.key not in picks:
                raise InvalidChoices(f"Missing pick for group {group.key}.")
        kit_groups = [group for group in groups if group.source not in take_gold]
        class_picks = {g.slug: picks[g.key] for g in kit_groups if g.source == "class"}
        bg_picks = {g.slug: picks[g.key] for g in kit_groups if g.source == "background"}

    lines: list[LedgerLine] = []
    total_coins = 0

    # 1. Class equipment - match by class_option FK + level range
    character_level = character.level or 1
    class_entry, bg_entry = _matched_entries(character, template)

    if class_entry and "class" in take_gold:
        total_coins += class_entry.gold_option_cp
    elif class_entry:
        # Add class entry coins
        total_coins += class_entry.coins_cp

        granted_lines, line_coins = _granted_lines(class_entry.lines, picks=class_picks)
        lines.extend(granted_lines)
        total_coins += line_coins

    # 2. Background equipment - only if character has background_option
    if bg_entry is not None and "background" in take_gold:
        total_coins += bg_entry.gold_option_cp
    elif bg_entry is not None:
        # Add background entry coins
        total_coins += bg_entry.coins_cp

        granted_lines, line_coins = _granted_lines(bg_entry.lines, picks=bg_picks)
        lines.extend(granted_lines)
        total_coins += line_coins

    # 3. Level coins and coin bag for level > 1
    if character_level > 1:
        level_coins_entry = (
            template.level_coins.select_related("coin_bag")
            .filter(
                level=character_level,
            )
            .first()
        )

        if level_coins_entry:
            total_coins += level_coins_entry.coins_cp
            # Grant the coin bag if the row has one
            if level_coins_entry.coin_bag_id:
                lines.append(
                    LedgerLine(
                        item=level_coins_entry.coin_bag,
                        quantity=1,
                        coins=0,
                    )
                )

    # Note: approved magic item requests are already granted immediately by
    # request_decide (approve). They are intentionally NOT re-granted here to
    # avoid a double grant when the character later claims starting equipment.

    # If nothing to grant, return None (but keep the reasons)
    if not lines and total_coins == 0:
        return StartingEquipmentResult(entry=None, reasons=reasons)

    # Create the ledger entry
    entry_lines = lines.copy()
    if total_coins > 0:
        entry_lines.append(LedgerLine(item=None, quantity=0, coins=total_coins))

    entry = ledger_record(
        character=character,
        kind=LedgerEntry.Kind.AWARD,
        lines=entry_lines,
        note=_ledger_note(take_gold),
        actor=actor,
    )

    return StartingEquipmentResult(entry=entry, reasons=reasons)


def grant_preview(
    character: "Character", template: "StartingEquipmentTemplate | None"
) -> tuple[list[tuple["Item", int]], int]:
    """Return ``(items, coins_cp)`` a plain claim would grant, with no writes.

    Mirrors the grant steps of ``apply_starting_equipment`` with no picks and no
    gold option. Quantities are merged per item.
    """
    if template is None:
        return [], 0
    lines: list[LedgerLine] = []
    total_coins = 0
    class_entry, bg_entry = _matched_entries(character, template)
    for entry in (class_entry, bg_entry):
        if entry is not None:
            total_coins += entry.coins_cp
            granted_lines, line_coins = _granted_lines(entry.lines)
            lines.extend(granted_lines)
            total_coins += line_coins
    level = character.level or 1
    if level > 1:
        level_coins_entry = (
            template.level_coins.select_related("coin_bag").filter(level=level).first()
        )
        if level_coins_entry:
            total_coins += level_coins_entry.coins_cp
            if level_coins_entry.coin_bag_id:
                lines.append(LedgerLine(item=level_coins_entry.coin_bag, quantity=1, coins=0))
    merged: dict[int, list] = {}
    for line in lines:
        if line.item is None:
            continue
        row = merged.setdefault(line.item.pk, [line.item, 0])
        row[1] += line.quantity
    return [(item, qty) for item, qty in merged.values()], total_coins


def _ledger_note(take_gold) -> str:
    if not take_gold:
        return "Starting equipment"
    return f"Starting equipment (gold instead of {' and '.join(sorted(take_gold))} kit)"


def claim_starting_equipment(
    character: "Character",
    template: "StartingEquipmentTemplate | None",
    actor: "User | None",
    picks: dict[str, int] | None = None,
    take_gold: frozenset[str] = frozenset(),
) -> StartingEquipmentResult:
    """Claim starting equipment exactly once, atomically.

    Re-checks ``starting_equipment_claimed`` inside a row lock so a concurrent
    or repeated claim can never grant twice. Sets the claimed flag only when an
    entry is actually granted, so a template that grants nothing leaves the
    character unclaimed and able to retry later.

    Args:
        character: The character to claim for.
        template: The active starting equipment template (may be None).
        actor: The user performing the claim.
        picks: Optional mapping of group key to chosen line id.

    Returns:
        StartingEquipmentResult with the granted entry (or None) and reasons.

    Raises:
        AlreadyClaimed: If starting equipment was already claimed.
    """
    with transaction.atomic():
        locked = Character.objects.select_for_update().get(pk=character.pk)
        if not life.can_act(locked):
            raise CharacterCannotClaim(life.act_block_reason(locked))
        if locked.starting_equipment_claimed:
            raise AlreadyClaimed("Starting equipment has already been claimed for this character.")
        result = apply_starting_equipment(locked, template, actor, picks=picks, take_gold=take_gold)
        if result.entry is not None:
            locked.starting_equipment_claimed = True
            locked.save(update_fields=["starting_equipment_claimed"])
        return result


# Backward-compatible module-level function wrapper
__all__ = [
    "apply_starting_equipment",
    "claim_starting_equipment",
    "explain_starting_equipment",
    "get_choice_groups",
    "grant_preview",
    "gold_options",
    "needs_choices",
    "would_grant",
    "AlreadyClaimed",
    "InvalidChoices",
    "CharacterCannotClaim",
    "Reason",
    "ChoiceOption",
    "ChoiceGroup",
    "StartingEquipmentResult",
]
