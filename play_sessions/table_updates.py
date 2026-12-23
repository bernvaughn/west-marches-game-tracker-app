"""One checked shape for a table's update, from an agent or a guest GM.

Nothing here writes to the database.
"""

from accounts.features import feature_enabled
from items.models import Item
from ledger.services import Line
from play_sessions.wrapup import WrapupData
from player_characters.models import Character

AMOUNT_FIELDS = ("xp", "points", "coins_cp")
NOT_IN_CLUB = "Character {id} is not a character of this club."
ITEM_NOT_OK = "Item {id} is not an item of this club that you can give."


class PayloadError(Exception):
    """A payload is wrong. `errors` holds plain sentences."""

    def __init__(self, errors):
        self.errors = list(errors)
        super().__init__("; ".join(self.errors))


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _amount(source, key, label, errors):
    """Return an int, or None when the key is missing or null."""
    value = source.get(key)
    if value is None:
        return None
    if not _is_int(value):
        errors.append(f"{label} must be a whole number.")
        return None
    return value


def _shape(payload):
    """Check the shape. Return the cleaned payload before club checks, and errors."""
    errors = []
    played_raw = payload.get("played", [])
    lines_raw = payload.get("characters", [])
    recap = payload.get("recap")
    if recap is None:
        recap = ""
    if not isinstance(played_raw, list):
        errors.append("played must be a list.")
        played_raw = []
    if not isinstance(lines_raw, list):
        errors.append("characters must be a list.")
        lines_raw = []
    if not isinstance(recap, str):
        errors.append("recap must be text.")
        recap = ""

    played = []
    for cid in played_raw:
        if not _is_int(cid):
            errors.append("Each id in played must be a whole number.")
        elif cid not in played:
            played.append(cid)

    lines = []
    for raw in lines_raw:
        if not isinstance(raw, dict) or not _is_int(raw.get("character_id")):
            errors.append("Each line in characters must be an object with a character_id.")
            continue
        cid = raw["character_id"]
        line = {"character_id": cid}
        for key in AMOUNT_FIELDS:
            value = _amount(raw, key, f"{key} for character {cid}", errors)
            if value is not None:
                line[key] = value
        items_raw = raw.get("items") or []
        items = []
        if not isinstance(items_raw, list):
            errors.append(f"items for character {cid} must be a list.")
            items_raw = []
        for item_raw in items_raw:
            if not isinstance(item_raw, dict) or not _is_int(item_raw.get("item_id")):
                errors.append(f"Each item for character {cid} must have an item_id.")
                continue
            item_id = item_raw["item_id"]
            quantity = _amount(item_raw, "quantity", f"quantity of item {item_id}", errors)
            if quantity is None:
                quantity = 1 if "quantity" not in item_raw else None
            items.append({"item_id": item_id, "quantity": quantity})
        line["items"] = items
        lines.append(line)
    return {"played": played, "characters": lines, "recap": recap}, errors


def validate_payload(payload, table, proposer):
    """Return the cleaned payload, or raise PayloadError listing every problem."""
    if not isinstance(payload, dict):
        raise PayloadError(["The update must be an object."])
    cleaned, errors = _shape(payload)
    if errors:
        raise PayloadError(errors)

    club = table.session.club
    played = cleaned["played"]
    lines = cleaned["characters"]

    ids = set(played) | {line["character_id"] for line in lines}
    characters = {
        c.pk: c for c in Character.objects.filter(club=club, pk__in=ids).select_related("owner")
    }
    for cid in sorted(ids - set(characters)):
        errors.append(NOT_IN_CLUB.format(id=cid))

    seen = set()
    for line in lines:
        cid = line["character_id"]
        if cid not in played:
            errors.append(f"Character {cid} has a line but is not in played.")
        if cid in seen:
            errors.append(f"Character {cid} has more than one line.")
        seen.add(cid)
        for key in AMOUNT_FIELDS:
            if key in line and line[key] <= 0:
                errors.append(f"{key} for character {cid} must be a positive whole number.")
        for item in line["items"]:
            if item["quantity"] is not None and item["quantity"] <= 0:
                errors.append(
                    f"quantity of item {item['item_id']} must be a positive whole number."
                )

    item_ids = {item["item_id"] for line in lines for item in line["items"]}
    good_items = set(
        Item.objects.filter(club=club, pk__in=item_ids, retired=False).values_list("pk", flat=True)
    )
    for item_id in sorted(item_ids - good_items):
        errors.append(ITEM_NOT_OK.format(id=item_id))

    if any("points" in line for line in lines) and not feature_enabled(club, "downtime"):
        errors.append("Downtime is off in this club, so a line cannot give points.")

    if table.gm_is_guest and proposer is not None and proposer.pk == table.gm_id:
        for line in lines:
            character = characters.get(line["character_id"])
            if character is not None and character.owner.user_id == proposer.pk:
                errors.append(f"You cannot give rewards to your own character {character.name}.")

    if errors:
        raise PayloadError(errors)
    for line in lines:
        for item in line["items"]:
            if item["quantity"] is None:
                item["quantity"] = 1
    return cleaned


def payload_to_wrapup_data(payload, table):
    """Turn a validated payload into WrapupData. Two queries, no writes."""
    club = table.session.club
    lines = payload["characters"]
    item_ids = {item["item_id"] for line in lines for item in line["items"]}
    characters = {c.pk: c for c in Character.objects.filter(club=club, pk__in=payload["played"])}
    items = {i.pk: i for i in Item.objects.filter(club=club, pk__in=item_ids)}

    data = WrapupData(
        played={characters[cid]: True for cid in payload["played"]},
        recap=payload["recap"],
    )
    for line in lines:
        character = characters[line["character_id"]]
        loot = []
        if line.get("coins_cp"):
            loot.append(Line(coins=line["coins_cp"]))
        for item in line["items"]:
            loot.append(Line(item=items[item["item_id"]], quantity=item["quantity"]))
        if loot:
            data.loot[character] = loot
        if "xp" in line:
            data.xp[character] = line["xp"]
        if "points" in line:
            data.points[character] = line["points"]
    return data
