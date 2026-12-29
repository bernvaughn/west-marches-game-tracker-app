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
from ledger.services import Line
from play_sessions.core import character_is_active
from play_sessions.models import TableUpdate
from play_sessions.table_access import can_finalize_table
from play_sessions.tables import table_link, table_wrapup
from play_sessions.wrapup import WrapupData, save_wrapup
from player_characters.models import Character
from player_items.models import PlayerNotice

AMOUNT_FIELDS = ("xp", "points", "coins_cp")
NOT_IN_CLUB = "Character {id} is not a character of this club."
INACTIVE = "Character {name} ({id}) is {why}, so they cannot be in played."
ITEM_NOT_OK = "Item {id} is not an item of this club that you can give."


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
