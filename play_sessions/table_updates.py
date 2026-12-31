"""One checked shape for a table's update, from an agent or a guest GM.

The check and the payload conversion write nothing. The decide helpers at the end
apply, return or reject a pending update.
"""

from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.utils import timezone

from accounts.features import feature_enabled
from accounts.permissions import membership_in
from items.models import Item
from ledger.models import LootParcel
from ledger.services import Line
from map.models import HexMap, Location, LocationCredit
from play_sessions.core import character_is_active
from play_sessions.models import TableUpdate
from play_sessions.table_access import can_finalize_table
from play_sessions.tables import table_link, table_wrapup
from play_sessions.wrapup import WrapupData, save_wrapup
from play_sessions.wrapup_split import merge_lines, parcel_pieces
from player_characters.models import Character
from player_items.models import PlayerNotice

AMOUNT_FIELDS = ("xp", "points", "coins_cp")
NOT_IN_CLUB = "Character {id} is not a character of this club."
INACTIVE = "Character {name} ({id}) is {why}, so they cannot be in played."
ITEM_NOT_OK = "Item {id} is not an item of this club that you can give."
NOT_A_PARCEL = "Parcel {id} is not a parcel of this club that you can use here."
GIVEN_OUT = "{name} was already given out."


class PayloadError(Exception):
    """A payload is wrong. `errors` holds plain sentences."""

    def __init__(self, errors):
        self.errors = list(errors)
        super().__init__("; ".join(self.errors))


def _why_inactive(character):
    if character.is_dead:
        return "dead"
    if character.is_archived:
        return "retired"
    return "not active (their player left)"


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


LINE_KEY_ORDER = ("character_id", "xp", "points", "coins_cp", "items")
LINE_KEYS = set(LINE_KEY_ORDER)
ITEM_KEYS = {"item_id", "quantity"}
SHARE_KEYS = {"character_id", "coins_cp", "items"}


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
        unknown = sorted(str(k) for k in set(raw) - LINE_KEYS)
        if unknown:
            errors.append(
                f"Character {cid}'s line has unknown keys {', '.join(unknown)}. "
                f"Allowed keys: {', '.join(LINE_KEY_ORDER)}."
            )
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
            unknown = sorted(str(k) for k in set(item_raw) - ITEM_KEYS)
            if unknown:
                errors.append(
                    f"Item {item_id} for character {cid} has unknown keys "
                    f"{', '.join(unknown)}. Allowed keys: item_id, quantity."
                )
            quantity = _amount(item_raw, "quantity", f"quantity of item {item_id}", errors)
            if quantity is None:
                quantity = 1 if "quantity" not in item_raw else None
            items.append({"item_id": item_id, "quantity": quantity})
        line["items"] = items
        lines.append(line)
    cleaned = {"played": played, "characters": lines, "recap": recap}
    locations = _id_list(payload.get("locations", []), "locations", errors)
    kind = payload.get("credit_kind", LocationCredit.Kind.DISCOVERED)
    if kind not in LocationCredit.Kind.values:
        errors.append("credit_kind must be discovered or explored.")
    if locations:
        cleaned["locations"] = locations
        cleaned["credit_kind"] = kind
    visited = _visited_tiles(payload.get("visited_tiles"), errors)
    if visited:
        cleaned["visited_tiles"] = visited
    parcels = _id_list(payload.get("parcels"), "parcels", errors)
    splits = _splits(payload.get("splits"), errors)
    if parcels:
        cleaned["parcels"] = parcels
    if splits:
        cleaned["splits"] = splits
    return cleaned, errors


MAX_VISITED_TILES = 50
TILE_KEYS = {"map_id", "q", "r"}


def _visited_tiles(raw, errors):
    if raw is None:
        return []
    if not isinstance(raw, list):
        errors.append("visited_tiles must be a list.")
        return []
    if len(raw) > MAX_VISITED_TILES:
        errors.append(f"visited_tiles has at most {MAX_VISITED_TILES} tiles.")
        return []
    tiles = []
    for entry in raw:
        if not isinstance(entry, dict) or not all(_is_int(entry.get(k)) for k in TILE_KEYS):
            errors.append(
                "Each tile in visited_tiles must have a map_id, q and r as whole numbers."
            )
            continue
        unknown = sorted(str(k) for k in set(entry) - TILE_KEYS)
        if unknown:
            errors.append(
                f"A tile in visited_tiles has unknown keys {', '.join(unknown)}. "
                "Allowed keys: map_id, q, r."
            )
            continue
        tile = {"map_id": entry["map_id"], "q": entry["q"], "r": entry["r"]}
        if tile not in tiles:
            tiles.append(tile)
    return tiles


def _id_list(raw, field, errors):
    if raw is None and field == "parcels":
        return []
    if not isinstance(raw, list):
        errors.append(f"{field} must be a list.")
        return []
    ids = []
    for pk in raw:
        if not _is_int(pk):
            errors.append(f"Each id in {field} must be a whole number.")
        elif pk not in ids:
            ids.append(pk)
    return ids


def _share(raw, parcel_id, errors):
    if not isinstance(raw, dict) or not _is_int(raw.get("character_id")):
        errors.append(f"Each share of parcel {parcel_id} must be an object with a character_id.")
        return None
    cid = raw["character_id"]
    unknown = sorted(str(k) for k in set(raw) - SHARE_KEYS)
    if unknown:
        errors.append(
            f"A share of parcel {parcel_id} for character {cid} has unknown keys "
            f"{', '.join(unknown)}. Allowed keys: character_id, coins_cp, items."
        )
    share = {"character_id": cid}
    coins = _amount(raw, "coins_cp", f"coins_cp for character {cid}", errors)
    if coins is not None:
        share["coins_cp"] = coins
    items_raw = raw.get("items") or []
    if not isinstance(items_raw, list):
        errors.append(f"items for character {cid} must be a list.")
        items_raw = []
    items = []
    for item_raw in items_raw:
        if not isinstance(item_raw, dict) or not _is_int(item_raw.get("item_id")):
            errors.append(f"Each item for character {cid} must have an item_id.")
            continue
        quantity = _amount(item_raw, "quantity", f"quantity of item {item_raw['item_id']}", errors)
        if quantity is None and "quantity" not in item_raw:
            quantity = 1
        items.append({"item_id": item_raw["item_id"], "quantity": quantity})
    share["items"] = items
    return share


def _splits(raw, errors):
    if raw is None:
        return []
    if not isinstance(raw, list):
        errors.append("splits must be a list.")
        return []
    out = []
    for entry in raw:
        if not isinstance(entry, dict) or not _is_int(entry.get("parcel_id")):
            errors.append("Each entry in splits must be an object with a parcel_id.")
            continue
        pid = entry["parcel_id"]
        if any(done["parcel_id"] == pid for done in out):
            errors.append(f"Parcel {pid} is in splits more than once.")
            continue
        shares_raw = entry.get("shares")
        if not isinstance(shares_raw, list):
            errors.append(f"shares of parcel {pid} must be a list.")
            shares_raw = []
        shares = []
        for raw_share in shares_raw:
            share = _share(raw_share, pid, errors)
            if share is None:
                continue
            if any(s["character_id"] == share["character_id"] for s in shares):
                errors.append(
                    f"Parcel {pid} has more than one share for character {share['character_id']}."
                )
                continue
            shares.append(share)
        out.append({"parcel_id": pid, "shares": shares})
    return out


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

    splits = cleaned.get("splits", [])
    share_ids = {share["character_id"] for entry in splits for share in entry["shares"]}
    ids = set(played) | {line["character_id"] for line in lines} | share_ids
    characters = {
        c.pk: c for c in Character.objects.filter(club=club, pk__in=ids).select_related("owner")
    }
    for cid in sorted(ids - set(characters)):
        errors.append(NOT_IN_CLUB.format(id=cid))

    for cid in sorted(characters):
        character = characters[cid]
        if not character_is_active(character):
            errors.append(
                INACTIVE.format(name=character.name, id=cid, why=_why_inactive(character))
            )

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

    _check_parcels(cleaned, club, errors)

    if locations := cleaned.get("locations"):
        if not feature_enabled(club, "map"):
            errors.append("The map is off in this club, so an update cannot credit locations.")
        else:
            found = Location.objects.for_club(club).in_bulk(locations)
            for pk in locations:
                if pk not in found:
                    errors.append(f"Location {pk} is not a location of this club.")

    if visited := cleaned.get("visited_tiles"):
        if not feature_enabled(club, "map"):
            errors.append("The map is off in this club, so an update cannot record visits.")
        else:
            good = set(
                HexMap.objects.filter(
                    club=club, archived=False, pk__in={t["map_id"] for t in visited}
                ).values_list("pk", flat=True)
            )
            for map_id in sorted({t["map_id"] for t in visited} - good):
                errors.append(f"Map {map_id} is not a map of this club that you can use.")

    if any("points" in line for line in lines) and not feature_enabled(club, "downtime"):
        errors.append("Downtime is off in this club, so a line cannot give points.")

    if table.gm_is_guest and proposer is not None and proposer.pk == table.gm_id:
        for line in lines:
            character = characters.get(line["character_id"])
            if character is not None and character.owner.user_id == proposer.pk:
                errors.append(f"You cannot give rewards to your own character {character.name}.")
        for cid in sorted(share_ids):
            character = characters.get(cid)
            if character is not None and character.owner.user_id == proposer.pk:
                errors.append(f"You cannot give rewards to your own character {character.name}.")

    if errors:
        raise PayloadError(errors)
    for line in lines:
        for item in line["items"]:
            if item["quantity"] is None:
                item["quantity"] = 1
    return cleaned


def _load_parcels(club, ids):
    return {
        p.pk: p
        for p in LootParcel.objects.for_club(club)
        .filter(pk__in=ids)
        .prefetch_related("lines__item")
    }


def _check_parcels(cleaned, club, errors):
    """Check the one-time parcels and the split shares against the parcels themselves."""
    picked = cleaned.get("parcels", [])
    splits = cleaned.get("splits", [])
    played = set(cleaned["played"])
    found = _load_parcels(club, set(picked) | {entry["parcel_id"] for entry in splits})
    for pid in picked:
        parcel = found.get(pid)
        if parcel is None or parcel.kind != LootParcel.Kind.EACH or not parcel.one_time:
            errors.append(NOT_A_PARCEL.format(id=pid))
        elif parcel.given_out_wrapup_id is not None:
            errors.append(GIVEN_OUT.format(name=parcel.name))
    for entry in splits:
        parcel = found.get(entry["parcel_id"])
        if parcel is None or parcel.kind != LootParcel.Kind.SHARED:
            errors.append(NOT_A_PARCEL.format(id=entry["parcel_id"]))
            continue
        if parcel.given_out_wrapup_id is not None:
            errors.append(GIVEN_OUT.format(name=parcel.name))
            continue
        pieces = {p.key: p for p in parcel_pieces(parcel)}
        by_item = {p.item.pk: p for p in pieces.values() if p.item is not None}
        totals = {}
        for share in entry["shares"]:
            cid = share["character_id"]
            if cid not in played:
                errors.append(f"Character {cid} has a share of {parcel.name} but is not in played.")
            coins = share.get("coins_cp")
            if coins is not None:
                if coins <= 0:
                    errors.append(f"coins_cp for character {cid} must be a positive whole number.")
                else:
                    totals["coins"] = totals.get("coins", 0) + coins
            for item in share["items"]:
                piece = by_item.get(item["item_id"])
                if piece is None:
                    errors.append(f"Item {item['item_id']} is not in {parcel.name}.")
                elif item["quantity"] is None or item["quantity"] <= 0:
                    errors.append(
                        f"quantity of item {item['item_id']} must be a positive whole number."
                    )
                else:
                    totals[piece.key] = totals.get(piece.key, 0) + item["quantity"]
        for key, given in totals.items():
            piece = pieces.get(key)
            if piece is None:
                errors.append(f"{parcel.name} holds no coins.")
            elif given > piece.total:
                errors.append(
                    f"{parcel.name}: you gave out more {piece.name} than the parcel holds."
                )


def taken_parcels(payload, club):
    """Names of the payload's one-time parcels that are given out or gone."""
    ids = [pid for pid in payload.get("parcels", []) if isinstance(pid, int)]
    ids += [
        entry["parcel_id"]
        for entry in payload.get("splits", [])
        if isinstance(entry.get("parcel_id"), int)
    ]
    found = _load_parcels(club, ids)
    names = []
    for pid in dict.fromkeys(ids):
        parcel = found.get(pid)
        if parcel is None:
            names.append("A parcel")
        elif parcel.given_out_wrapup_id is not None:
            names.append(parcel.name)
    return names


def payload_to_wrapup_data(payload, table):
    """Turn a validated payload into WrapupData. No writes."""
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
    if locations := payload.get("locations"):
        data.map_credits = [
            (location, payload["credit_kind"])
            for location in Location.objects.for_club(club).filter(pk__in=locations)
        ]
    if visited := payload.get("visited_tiles"):
        maps = HexMap.objects.in_bulk({t["map_id"] for t in visited})
        data.visits = [(maps[t["map_id"]], t["q"], t["r"]) for t in visited if t["map_id"] in maps]
    _add_parcels(data, payload, club, characters)
    return data


def _add_parcels(data, payload, club, characters):
    """Merge the split shares into each character's loot and list the one-time parcels."""
    ids = list(payload.get("parcels", []))
    ids += [entry["parcel_id"] for entry in payload.get("splits", [])]
    found = _load_parcels(club, ids)
    for pid in payload.get("parcels", []):
        if pid in found:
            data.parcels.append(found[pid])
    for entry in payload.get("splits", []):
        parcel = found.get(entry["parcel_id"])
        if parcel is None:
            continue
        if parcel.one_time:
            data.parcels.append(parcel)
        items = {p.item.pk: p.item for p in parcel_pieces(parcel) if p.item is not None}
        for share in entry["shares"]:
            character = characters.get(share["character_id"])
            if character is None:
                continue
            loot = list(data.loot.get(character, []))
            if share.get("coins_cp"):
                loot.append(Line(coins=share["coins_cp"]))
            for item in share["items"]:
                if item["item_id"] in items:
                    loot.append(Line(item=items[item["item_id"]], quantity=item["quantity"]))
            if loot:
                data.loot[character] = merge_lines(loot)


class UpdateDecided(Exception):
    """The update is not pending any more."""


class NoteRequired(Exception):
    """Send back needs a note."""


NOTE_REQUIRED = "Write a note that says what to fix."
ALREADY_DECIDED = "Someone already decided this update."
OUTCOME_WORDS = {
    TableUpdate.Status.APPLIED: "approved",
    TableUpdate.Status.RETURNED: "sent back",
    TableUpdate.Status.REJECTED: "rejected",
}


def _lock_pending(update, by):
    """Lock the update row. Refuse when it is decided or `by` may not decide it."""
    locked = (
        TableUpdate.objects.select_for_update()
        .select_related("table__session__club", "proposed_by")
        .get(pk=update.pk)
    )
    if not can_finalize_table(by, locked.table):
        raise PermissionDenied
    if locked.status != TableUpdate.Status.PENDING:
        raise UpdateDecided(ALREADY_DECIDED)
    return locked


def _decide(locked, by, status, note="", wrapup=None):
    locked.status = status
    locked.note = note
    locked.decided_by = by
    locked.decided_at = timezone.now()
    locked.wrapup = wrapup
    locked.save(update_fields=["status", "note", "decided_by", "decided_at", "wrapup"])
    _notify(locked, by)


def _notify(update, by):
    """Tell the proposer how it went. Nobody to tell when they decided it themselves."""
    proposer = update.proposed_by
    if proposer is None or proposer.pk == by.pk:
        return
    club = update.table.session.club
    membership = membership_in(proposer, club.pk)
    if membership is None:
        return
    table = update.table
    text = (
        f"Your update for {table.label} at {table.session.title} "
        f"was {OUTCOME_WORDS[update.status]}."
    )
    if update.note:
        text += f" Game master note: {update.note}"
    PlayerNotice.objects.create(
        club=club,
        membership=membership,
        kind=PlayerNotice.Kind.GENERIC,
        text=text,
        table_update=update,
    )


def dismiss_sent_back_notices(table):
    PlayerNotice.objects.filter(
        table_update__table=table,
        table_update__status=TableUpdate.Status.RETURNED,
        dismissed_at__isnull=True,
    ).update(dismissed_at=timezone.now())


def notice_link(notice):
    update = notice.table_update
    if update is None:
        return None
    table = update.table
    if update.status == TableUpdate.Status.RETURNED and table_wrapup(table) is None:
        return "Fix the update", table_link("wrapup", table)
    if update.status == TableUpdate.Status.APPLIED:
        return "See what was applied", table_link("wrapup", table)
    return None


def approve_update(update, by, data):
    """Save the (edited) wrap-up for the table and mark the update applied."""
    with transaction.atomic():
        locked = _lock_pending(update, by)
        table = locked.table
        wrapup = save_wrapup(table.session, by, data, table=table)
        dismiss_sent_back_notices(table)
        _decide(locked, by, TableUpdate.Status.APPLIED, wrapup=wrapup)
    return wrapup


def send_back_update(update, by, note):
    """Return the update with a required note. The table is a draft again."""
    note = (note or "").strip()
    if not note:
        raise NoteRequired(NOTE_REQUIRED)
    with transaction.atomic():
        _decide(_lock_pending(update, by), by, TableUpdate.Status.RETURNED, note=note)


def reject_update(update, by, note=""):
    """Reject the update. The note is optional."""
    with transaction.atomic():
        _decide(
            _lock_pending(update, by), by, TableUpdate.Status.REJECTED, note=(note or "").strip()
        )


CLOSED_BY_WRAPUP = "A GM wrapped up the table directly, so this update was closed."
CLOSED_ALREADY_DONE = "The table was already wrapped up, so this update was closed."


def close_waiting_updates(table, by, note):
    """Reject every pending update of the table with a reason. The proposer gets a notice."""
    waiting = (
        TableUpdate.objects.select_for_update()
        .select_related("table__session__club", "proposed_by")
        .filter(table=table, status=TableUpdate.Status.PENDING)
    )
    for locked in list(waiting):
        _decide(locked, by, TableUpdate.Status.REJECTED, note=note)
