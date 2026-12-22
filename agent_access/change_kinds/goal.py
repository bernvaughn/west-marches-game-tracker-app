"""Shared validation, snapshot and diff helpers for the goal_create and goal_update kinds."""

from django.utils import timezone

from shops.buildings import Building

from .base import ChangeInvalid, DiffRow, fail, fmt_value, is_whole

FIELDS = (
    "name",
    "description",
    "building",
    "street_position",
    "coins_needed",
    "points_needed",
)
NEED_FIELDS = ("coins_needed", "points_needed", "item_needs")
LOCKED_MESSAGE = "Needs are locked after the first gift."
NO_NEED_MESSAGE = "Set at least one need: coins, an item or downtime points."
MAX_ITEM_ROWS = 10
BUILDING_LABELS = dict(Building.choices)

# kind -> (id key, ref key or None, model path)
REWARD_KEYS = {
    "shop": ("shop_id", "shop_ref"),
    "quest": ("quest_id", "quest_ref"),
    "downtime": ("downtime_action_id", "downtime_action_ref"),
    "location": ("location_id", None),
}


def _model(kind):
    from downtime.models import DowntimeAction
    from map.models import Location
    from quests.models import Quest
    from shops.models import Shop

    return {
        "shop": Shop,
        "quest": Quest,
        "downtime": DowntimeAction,
        "location": Location,
    }[kind]


def _kind_label(kind):
    from goals.models import GoalReward

    return GoalReward.Kind(kind).label.lower()


def _whole(value, field, errors, *, minimum=0):
    if not is_whole(value) or value < minimum:
        errors[field] = f"{field} must be a whole number, {minimum} or more."
        return None
    return value


def clean_fields(raw, errors, *, creating) -> dict:
    """Validate the scalar fields present in raw. Create fills the defaults."""
    cleaned = {}
    if creating or "name" in raw:
        name = raw.get("name")
        name = name.strip() if isinstance(name, str) else ""
        if not name:
            errors["name"] = "Name is required."
        elif len(name) > 120:
            errors["name"] = "Name exceeds 120 characters"
        else:
            cleaned["name"] = name
    if "description" in raw or creating:
        description = raw.get("description")
        if description is None:
            description = ""
        if not isinstance(description, str):
            errors["description"] = "Description must be text."
        else:
            cleaned["description"] = description.strip()
    if "building" in raw or creating:
        building = raw.get("building")
        if building in (None, ""):
            if creating:
                cleaned["building"] = Building.GUILD_HALL.value
            else:
                errors["building"] = "Building cannot be blank."
        elif building not in Building.values:
            errors["building"] = (
                f"{building!r} is not a valid building. Valid values: {', '.join(Building.values)}."
            )
        else:
            cleaned["building"] = building
    if "street_position" in raw or creating:
        position = raw.get("street_position")
        if position in (None, ""):
            if creating:
                cleaned["street_position"] = 0
        else:
            value = _whole(position, "street_position", errors)
            if value is not None:
                if value or creating:
                    cleaned["street_position"] = value
    for field in ("coins_needed", "points_needed"):
        if field in raw or creating:
            value = raw.get(field)
            value = 0 if value is None else _whole(value, field, errors)
            if value is not None:
                cleaned[field] = value
    return cleaned


def clean_item_needs(club, rows, errors) -> list | None:
    """Validate item_needs rows. Returns [{"item_id", "quantity"}] or None on error."""
    from items.models import Item

    if not isinstance(rows, list):
        errors["item_needs"] = "item_needs must be a list."
        return None
    if len(rows) > MAX_ITEM_ROWS:
        errors["item_needs"] = f"Send at most {MAX_ITEM_ROWS} item needs."
        return None
    cleaned, seen, failed = [], set(), False
    for index, row in enumerate(rows):
        prefix = f"item_needs[{index}]"
        if not isinstance(row, dict):
            errors[prefix] = f"{prefix} must be an object."
            failed = True
            continue
        unknown = set(row) - {"item_id", "item_ref", "quantity"}
        if unknown:
            errors[prefix] = f"unknown fields: {', '.join(sorted(unknown))}"
        elif row.get("item_ref") is not None:
            errors[prefix] = "item_ref only works inside a bundle (propose_bundle). Use item_id."
        elif not is_whole(row.get("item_id")):
            errors[prefix] = "item_id is required and must be a whole number."
        elif not is_whole(row.get("quantity")) or row["quantity"] < 1:
            errors[prefix] = "quantity must be a whole number, 1 or more."
        elif not Item.objects.for_club(club).filter(pk=row["item_id"], retired=False).exists():
            errors[prefix] = f"Unknown item id {row['item_id']}."
        elif row["item_id"] in seen:
            errors[prefix] = "Each item can appear only once."
        else:
            seen.add(row["item_id"])
            cleaned.append({"item_id": row["item_id"], "quantity": row["quantity"]})
            continue
        failed = True
    return None if failed else cleaned


def planned_keys(goal) -> set:
    """Keys ("shop:3") of the rewards planned on this goal and not yet opened."""
    if goal is None or goal.pk is None:
        return set()
    out = set()
    for row in goal.rewards.filter(opened_at__isnull=True):
        out.add(f"{row.kind}:{_target_id(row)}")
    return out


def _target_id(row):
    return {
        "shop": row.shop_id,
        "quest": row.quest_id,
        "downtime": row.downtime_action_id,
        "location": row.location_id,
    }[row.kind]


def reward_key(entry) -> str:
    kind = entry["kind"]
    return f"{kind}:{entry[REWARD_KEYS[kind][0]]}"


def clean_planned(club, rows, goal, errors) -> list | None:
    """Validate planned_rewards. Names resolve to ids. Returns cleaned rows or None."""
    from goals.models import ClubGoal
    from goals.rewards import plannable_rewards

    if not isinstance(rows, list):
        errors["planned_rewards"] = "planned_rewards must be a list."
        return None
    eligible = {w.key for w in plannable_rewards(goal or ClubGoal(club=club), timezone.localdate())}
    eligible |= planned_keys(goal)
    cleaned, seen, failed = [], set(), False
    for index, row in enumerate(rows):
        prefix = f"planned_rewards[{index}]"
        message = _clean_reward(club, row, eligible)
        if isinstance(message, str):
            errors[prefix] = message
            failed = True
        elif reward_key(message) in seen:
            errors[prefix] = "Each reward can appear only once."
            failed = True
        else:
            seen.add(reward_key(message))
            cleaned.append(message)
    return None if failed else cleaned


def _clean_reward(club, row, eligible):
    """Return a cleaned entry, or an error string."""
    if not isinstance(row, dict):
        return "Each planned reward must be an object."
    kind = row.get("kind")
    if kind not in REWARD_KEYS:
        return f"kind must be one of: {', '.join(REWARD_KEYS)}."
    id_key, ref_key = REWARD_KEYS[kind]
    noun = _kind_label(kind)
    allowed = {"kind", id_key, "name"} | ({ref_key} if ref_key else set())
    unknown = set(row) - allowed
    if unknown:
        return f"unknown fields for a {noun}: {', '.join(sorted(unknown))}"
    if ref_key and row.get(ref_key) is not None:
        return f"{ref_key} only works inside a bundle (propose_bundle). Use {id_key}."
    given = [k for k in (id_key, "name") if row.get(k) is not None]
    if len(given) != 1:
        return f"Give a {noun} with exactly one of {id_key} or name."
    model = _model(kind)
    if given[0] == id_key:
        if not is_whole(row[id_key]):
            return f"{id_key} must be a whole number."
        target = model.objects.for_club(club).filter(pk=row[id_key]).first()
        if target is None:
            return f"Unknown {noun} id {row[id_key]}."
    else:
        name = row["name"]
        found = list(model.objects.for_club(club).filter(name__iexact=str(name).strip())[:2])
        if not found:
            return f"No {noun} named {name!r} in this club."
        if len(found) > 1:
            return f"More than one {noun} is named {name!r}. Use {id_key}."
        target = found[0]
    if f"{kind}:{target.pk}" not in eligible:
        return f"The {noun} {target.name!r} cannot be planned now."
    return {"kind": kind, id_key: target.pk}


def check_has_need(coins, points, item_needs):
    if not (coins or points or item_needs):
        message = NO_NEED_MESSAGE
        fail({"item_needs": message})


def snapshot_goal(goal) -> dict:
    """Fields, needs and planned set of a goal. JSON-safe and stable for comparison."""
    return {
        "fields": {field: getattr(goal, field) for field in FIELDS},
        "needs": [
            {"item_id": n.item_id, "quantity": n.quantity}
            for n in goal.item_needs.order_by("item_id")
        ],
        "planned": sorted(planned_keys(goal)),
    }


def goal_matches(goal, recorded) -> bool:
    return snapshot_goal(goal) == recorded


def replace_needs(goal, needs) -> None:
    from goals.models import GoalItemNeed

    goal.item_needs.all().delete()
    GoalItemNeed.objects.bulk_create(
        GoalItemNeed(goal=goal, item_id=n["item_id"], quantity=n["quantity"]) for n in needs
    )


def entries_from_keys(keys) -> list[dict]:
    out = []
    for key in sorted(keys):
        kind, pk = key.split(":")
        out.append({"kind": kind, REWARD_KEYS[kind][0]: int(pk)})
    return out


def sync_planned(goal, wanted, current, actor) -> None:
    """Make the planned set equal `wanted` (a set of keys). Raises ChangeInvalid on refusal."""
    from goals.rewards import RewardError, plan_rewards, unplan_reward

    try:
        for row in goal.rewards.filter(opened_at__isnull=True):
            if f"{row.kind}:{_target_id(row)}" not in wanted:
                unplan_reward(goal, row.pk)
        add = [key for key in sorted(wanted) if key not in current]
        if add:
            plan_rewards(goal, add, actor, today=timezone.localdate())
    except RewardError as err:
        raise ChangeInvalid(str(err)) from err


def reward_label(key) -> str:
    kind, pk = key.split(":")
    target = _model(kind).objects.filter(pk=int(pk)).first()
    name = target.name if target is not None else f"#{pk}"
    return f"{_kind_label(kind).capitalize()}: {name}"


def _item_label(item_id, quantity) -> str:
    from items.models import Item

    item = Item.objects.filter(pk=item_id).first()
    return f"{quantity} x {item.name if item else f'item #{item_id}'}"


FIELD_LABELS = {
    "name": "Name",
    "description": "Description",
    "building": "Building",
    "street_position": "Street position",
    "coins_needed": "Coins needed (copper)",
    "points_needed": "Downtime points needed",
}


def _show(field, value):
    if field == "building":
        return fmt_value(BUILDING_LABELS.get(value, value))
    if field == "street_position" and not value:
        return "First free lot"
    return fmt_value(value)


def diff_rows(before, payload) -> list[DiffRow]:
    """Rows for the fields in payload, the needs and the planned set. `before` may be empty."""
    before = before or {}
    old_fields = before.get("fields", {})
    rows = []
    for field in FIELDS:
        if field in payload:
            old = _show(field, old_fields[field]) if field in old_fields else "—"
            rows.append(DiffRow(FIELD_LABELS[field], old, _show(field, payload[field])))
    if "item_needs" in payload:
        old = {n["item_id"]: n["quantity"] for n in before.get("needs", [])}
        new = {n["item_id"]: n["quantity"] for n in payload["item_needs"]}
        for item_id, quantity in new.items():
            label = f"Need: {_item_label(item_id, quantity)}"
            if old.get(item_id) == quantity:
                rows.append(DiffRow(label, "Same", "Same"))
            else:
                rows.append(DiffRow(label, _qty(old, item_id), "Needed"))
        for item_id, quantity in old.items():
            if item_id not in new:
                rows.append(DiffRow(f"Need: {_item_label(item_id, quantity)}", "Needed", "Removed"))
    if "planned_rewards" in payload:
        old = set(before.get("planned", []))
        new = {reward_key(e) for e in payload["planned_rewards"]}
        for key in sorted(new):
            label = f"Opens when finished: {reward_label(key)}"
            rows.append(
                DiffRow(label, "Planned", "Planned")
                if key in old
                else DiffRow(label, "—", "Planned")
            )
        for key in sorted(old - new):
            rows.append(DiffRow(f"Opens when finished: {reward_label(key)}", "Planned", "Removed"))
    return rows


def _qty(old, item_id):
    return f"{old[item_id]} needed" if item_id in old else "—"
