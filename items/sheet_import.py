"""Item catalogue CSV import: read, plan and apply.

``parse_upload`` turns CSV text into an ``ImportPlan`` and saves nothing.
``apply`` saves a plan in one transaction.
"""

import csv
import io
from dataclasses import dataclass, field

from django.core.exceptions import ValidationError
from django.db import transaction

from accounts.plan_limits import can_add, require_room

from . import armor, sheet_columns
from .enchanting import is_generated
from .models import Item
from .rarity import Rarity

MAX_BYTES = 1_048_576
MAX_ROWS = 2_000
SIGN_SALT = "items.sheet_import"
NAME_MAX = 200
NO_CHANGE = "No change."
ADD_PLAIN = "New rows make plain items. Leave unit_name blank and the units at 1."


@dataclass
class Add:
    row: int
    name: str
    values: dict
    magic_type: str
    description: str

    @property
    def rarity_text(self):
        return _rarity_text(self.values.get("rarity", ""))

    @property
    def value_text(self):
        return _value_text(self.values.get("value", 0))

    @property
    def weight_text(self):
        return _weight_text(self.values.get("weight"))

    @property
    def tags_text(self):
        return _tags_text(self.values.get("tags", []))

    @property
    def armor_text(self):
        unsaved = Item(
            armor_base_ac=self.values.get("armor_base_ac"),
            armor_dex=self.values.get("armor_dex", ""),
            ac_bonus=self.values.get("ac_bonus"),
        )
        return armor.describe(unsaved) or "—"


@dataclass
class Change:
    row: int
    item: Item
    values: dict
    diffs: list = field(default_factory=list)


@dataclass
class Skip:
    row: int
    name: str
    reason: str


@dataclass
class RowError:
    row: int
    column: str
    message: str


@dataclass
class ImportPlan:
    adds: list = field(default_factory=list)
    changes: list = field(default_factory=list)
    skips: list = field(default_factory=list)
    errors: list = field(default_factory=list)
    file_error: str = ""
    plan_check: object = None

    @property
    def ok(self):
        return (
            not self.file_error
            and not self.errors
            and (self.plan_check is None or self.plan_check.ok)
        )

    @property
    def has_work(self):
        return bool(self.adds or self.changes)


def read_upload(upload):
    """Return the text of an uploaded file. Raise ``ValidationError`` when unusable."""
    if upload.size > MAX_BYTES:
        raise ValidationError("The file is over 1 MB. Split it and upload the parts.")
    try:
        return upload.read().decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ValidationError("Save the file as CSV UTF-8 and upload it again.") from None


def _rarity_text(key):
    return Rarity(key).label if key else "—"


def _value_text(cp):
    return f"{sheet_columns.format_gp(cp)} gp"


def _weight_text(hundredths):
    return "unknown" if hundredths is None else f"{sheet_columns.format_lb(hundredths)} lb"


def _tags_text(tags):
    return "; ".join(tag.name for tag in tags) or "—"


def _tags_from_ids(ids, by_pk):
    return [by_pk[pk] for pk in ids if pk in by_pk]


def _display(key, value, tag_names=None):
    if key == "value":
        return _value_text(value)
    if key == "weight":
        return _weight_text(value)
    if key == "rarity":
        return _rarity_text(value)
    if key == "armor_base_ac":
        return "—" if value is None else str(value)
    if key == "armor_dex":
        return dict(armor.DEX_RULES).get(value, "—")
    if key == "ac_bonus":
        return "—" if value is None else f"{value:+d}"
    return _tags_text(value)


LABELS = {
    "value": "value_gp",
    "weight": "weight_lb",
    "rarity": "rarity",
    "tags": "tags",
    "armor_base_ac": "armor_base_ac",
    "armor_dex": "armor_dex",
    "ac_bonus": "ac_bonus",
}


def _read_rows(text):
    """Return ``(header, rows, error)``. ``rows`` holds ``(row_number, cells)``."""
    try:
        records = list(csv.reader(io.StringIO(text)))
    except csv.Error as exc:
        return None, [], f"The file is not valid CSV: {exc}."
    if not records:
        return None, [], "The file is empty. The first row must name the columns."
    header = [cell.strip().lower() for cell in records[0]]
    if "name" not in header:
        return None, [], "The file needs a name column."
    seen = set()
    for column in header:
        if column and column in seen:
            return None, [], f"The column {column} appears twice."
        seen.add(column)
    rows = [
        (number, record)
        for number, record in enumerate(records[1:], start=2)
        if any(cell.strip() for cell in record)
    ]
    if not rows:
        return None, [], "The file has no item rows."
    if len(rows) > MAX_ROWS:
        return None, [], f"The file has more than {MAX_ROWS:,} item rows. Split it."
    return header, rows, ""


def _cells(header, record):
    cells = {}
    for index, column in enumerate(header):
        if column and column not in cells:
            cells[column] = record[index] if index < len(record) else ""
    return cells


def _diffs(item, values):
    current = sheet_columns.current_values(item)
    new = sheet_columns.normalized(values)
    by_pk = {tag.pk: tag for tag in item.tags.all()}
    diffs = []
    for key in sheet_columns.EDITABLE:
        if key not in new or new[key] == current[key]:
            continue
        if key == "tags":
            by_pk.update({tag.pk: tag for tag in values["tags"]})
            old_text = _tags_text(_tags_from_ids(current["tags"], by_pk))
            new_text = _tags_text(values["tags"])
        else:
            old_text = _display(key, current[key])
            new_text = _display(key, new[key])
        diffs.append((LABELS[key], old_text, new_text))
    return diffs


class _Planner:
    def __init__(self, club):
        self.club = club
        self.plan = ImportPlan()
        self.by_id, self.by_name = {}, {}
        for item in Item.objects.filter(club=club).prefetch_related("tags"):
            self.by_id[item.pk] = item
            self.by_name.setdefault(item.name.strip().lower(), []).append(item)
        self.matched = {}
        self.added = {}

    def error(self, row, column, message):
        self.plan.errors.append(RowError(row, column, message))

    def match(self, row, cells):
        """Return ``(item, ok)``. ``item`` is None for a new row."""
        raw_id = sheet_columns._clean(cells.get("id", ""))
        if raw_id:
            item = self.by_id.get(int(raw_id)) if raw_id.isdigit() else None
            if item is None:
                self.error(row, "id", f"No item with id {raw_id} in this club.")
                return None, False
            return item, True
        name = sheet_columns._clean(cells.get("name", ""))
        if not name:
            self.error(row, "name", "Enter a name.")
            return None, False
        found = self.by_name.get(name.lower(), [])
        if len(found) > 1:
            self.error(
                row,
                "name",
                f"Two or more items are named {name}. Add the id column to say which one.",
            )
            return None, False
        return (found[0] if found else None), True

    def row(self, header, number, record):
        cells = _cells(header, record)
        item, ok = self.match(number, cells)
        if not ok:
            return
        if item is not None:
            self.change(number, cells, item)
        else:
            self.add(number, cells)

    def change(self, number, cells, item):
        if item.pk in self.matched:
            self.error(number, "id", f"Row {self.matched[item.pk]} already changes this item.")
            return
        self.matched[item.pk] = number
        if is_generated(item):
            self.plan.skips.append(Skip(number, item.name, sheet_columns.GENERATED_REASON))
            return
        values, errors = sheet_columns.parse_values(self.club, cells, item)
        for key, message in errors.items():
            self.error(number, sheet_columns.EDITABLE_COLUMNS[key], message)
        if errors:
            return
        diffs = _diffs(item, values)
        if diffs:
            self.plan.changes.append(Change(number, item, values, diffs))
        else:
            self.plan.skips.append(Skip(number, item.name, NO_CHANGE))

    def add(self, number, cells):
        name = sheet_columns._clean(cells.get("name", ""))
        if len(name) > NAME_MAX:
            self.error(number, "name", f"The name must be at most {NAME_MAX} characters.")
            return
        if name.lower() in self.added:
            self.error(
                number,
                "name",
                f"Row {self.added[name.lower()]} already adds an item with this name.",
            )
            return
        if sheet_columns._clean(cells.get("generated", "")).lower() == "yes":
            self.plan.skips.append(Skip(number, name, "Generated items cannot be added by import."))
            return
        units = [sheet_columns._clean(cells.get(c, "")) for c in ("value_units", "weight_units")]
        if sheet_columns._clean(cells.get("unit_name", "")) or any(
            u not in ("", "1") for u in units
        ):
            self.error(number, "unit_name", ADD_PLAIN)
            return
        values, errors = sheet_columns.parse_values(self.club, cells)
        if "value_gp" not in cells:
            values.setdefault("value", 0)
        for key, message in errors.items():
            self.error(number, sheet_columns.EDITABLE_COLUMNS[key], message)
        magic_type = ""
        try:
            magic_type = sheet_columns.parse_magic_type(cells.get("magic_type", ""))
        except ValidationError as exc:
            errors["magic_type"] = " ".join(exc.messages)
            self.error(number, "magic_type", errors["magic_type"])
        if errors:
            return
        self.added[name.lower()] = number
        description = sheet_columns._clean(cells.get("description", ""))
        self.plan.adds.append(Add(number, name, values, magic_type, description))


def parse_upload(club, text):
    """Plan the import of CSV ``text`` into ``club``. Saves nothing."""
    header, rows, file_error = _read_rows(text)
    if file_error:
        plan = ImportPlan(file_error=file_error)
        plan.plan_check = can_add(club, "items", 0)
        return plan
    planner = _Planner(club)
    for number, record in rows:
        planner.row(header, number, record)
    plan = planner.plan
    plan.plan_check = can_add(club, "items", len(plan.adds))
    return plan


def apply(club, plan):
    """Save every add and change in one transaction. Return ``(added, changed)``."""
    if not (plan.ok and plan.has_work):
        raise ValueError("The plan cannot be applied.")
    with transaction.atomic():
        if plan.adds:
            require_room(club, "items", len(plan.adds))
        for change in plan.changes:
            item = Item.objects.select_for_update().get(pk=change.item.pk, club=club)
            sheet_columns.apply_values(item, change.values)
        for add in plan.adds:
            item = Item.objects.create(
                club=club,
                name=add.name,
                description=add.description,
                magic_type=add.magic_type,
                rarity=add.values.get("rarity", ""),
                value_cp=add.values.get("value", 0),
                weight_hundredth_lb=add.values.get("weight"),
                armor_base_ac=add.values.get("armor_base_ac"),
                armor_dex=add.values.get("armor_dex", ""),
                ac_bonus=add.values.get("ac_bonus"),
            )
            if add.values.get("tags"):
                item.tags.set(add.values["tags"])
    return len(plan.adds), len(plan.changes)
