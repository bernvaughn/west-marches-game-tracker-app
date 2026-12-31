"""Agent tool: propose one table's whole update for a play session (story U995).

The tool only writes a pending `TableUpdate`. It never writes attendance, the ledger,
points or XP. A game master applies it on the site.
"""

from typing import Any

from django.db import IntegrityError, transaction
from django.urls import NoReverseMatch, reverse
from django.utils import timezone
from mcp.server.mcpserver import Context
from pydantic import BaseModel, ConfigDict, Field

from agent_access.mcp.limits import MAX_IDEMPOTENCY_KEY, MAX_INT
from agent_access.previews import COIN_UNIT_SENTENCE
from play_sessions.models import PlaySession, SessionTable, TableUpdate
from play_sessions.table_access import can_run_table
from play_sessions.table_updates import PayloadError, validate_payload
from play_sessions.tables import DONE, default_table, my_table, table_state

from .server import ToolError, agent_tool

MAX_LINES = 200
MAX_RECAP = 20000


class SessionItemLine(BaseModel):
    model_config = ConfigDict(extra="allow")

    item_id: int = Field(description="Id of a catalogue item that is not retired.")
    quantity: int | None = Field(None, description=f"How many, from 1 to {MAX_INT}. Default 1.")


class SessionCharacterLine(BaseModel):
    model_config = ConfigDict(extra="allow")

    character_id: int = Field(description="Id of a character. It must also be in `played`.")
    xp: int | None = Field(None, description=f"Experience points, from 1 to {MAX_INT}.")
    points: int | None = Field(None, description=f"Downtime points, from 1 to {MAX_INT}.")
    coins_cp: int | None = Field(
        None, description=f"Coins in copper pieces (cp), from 1 to {MAX_INT}. " + COIN_UNIT_SENTENCE
    )
    items: list[SessionItemLine] = Field(default_factory=list, description="Catalogue items.")


class ParcelShare(BaseModel):
    model_config = ConfigDict(extra="allow")

    character_id: int = Field(description="Id of a character. It must also be in `played`.")
    coins_cp: int | None = Field(
        None, description=f"Coins in copper pieces (cp), from 1 to {MAX_INT}. " + COIN_UNIT_SENTENCE
    )
    items: list[SessionItemLine] = Field(default_factory=list, description="Catalogue items.")


class ParcelSplit(BaseModel):
    model_config = ConfigDict(extra="allow")

    parcel_id: int = Field(description="Id of a shared parcel (see list_parcels).")
    shares: list[ParcelShare] = Field(description="What each character gets from the parcel.")


class VisitedTile(BaseModel):
    model_config = ConfigDict(extra="allow")

    map_id: int = Field(description="Id of a map of this club that is not archived.")
    q: int = Field(description="Tile column.")
    r: int = Field(description="Tile row.")


def _pending(table):
    return TableUpdate.objects.filter(table=table, status=TableUpdate.Status.PENDING).first()


def _pending_error(table, pending):
    return ToolError(
        f"{table.label} already has a pending update (id {pending.pk}). "
        "A game master must apply, send back or reject it first. "
        "Send it again with replace true to change your own pending update."
    )


def _foreign_error(table, pending):
    return ToolError(
        f"Update {pending.pk} for {table.label} was sent by someone else. "
        "A game master must decide it first."
    )


def _review_url(mcp_ctx, update):
    session = update.table.session
    try:
        path = reverse(
            "play_sessions:table_update",
            kwargs={"club_slug": session.club.slug, "pk": session.pk, "update_pk": update.pk},
        )
    except NoReverseMatch:
        return ""
    try:
        base = str(mcp_ctx.request_context.request.base_url).rstrip("/")
    except AttributeError:
        return path
    return base + path


def _serialize(update, mcp_ctx):
    table = update.table
    session = table.session
    url = _review_url(mcp_ctx, update)
    return {
        "update_id": update.pk,
        "status": update.status,
        "state": table_state(table),
        "session_id": session.pk,
        "table_id": table.pk,
        "table_name": table.label,
        "needs_real_gm": table.gm_is_guest,
        "review_url": url,
        "note": update.note,
        "payload": update.payload,
    }


def _existing(ctx, key):
    return (
        TableUpdate.objects.for_club(ctx.club)
        .select_related("table__session__club", "table__gm")
        .filter(connection=ctx.connection, idempotency_key=key)
        .first()
    )


def _resolve_table(ctx, session, table_id):
    if table_id is not None:
        table = SessionTable.objects.filter(session=session, pk=table_id).first()
        if table is None:
            raise ToolError(f"No table with id {table_id} in session {session.pk}.")
        return table
    return my_table(ctx.user, session) or default_table(session)


def _replace_pending(ctx, mcp_ctx, table, pending, key, cleaned):
    try:
        with transaction.atomic():
            locked = (
                TableUpdate.objects.select_for_update()
                .select_related("table__session__club", "table__gm")
                .get(pk=pending.pk)
            )
            if locked.status != TableUpdate.Status.PENDING:
                raise ToolError(
                    f"Update {locked.pk} for {table.label} was decided while you sent this. "
                    "Send it again."
                )
            locked.payload = cleaned
            locked.idempotency_key = key
            locked.save(update_fields=["payload", "idempotency_key"])
    except IntegrityError:
        existing = _existing(ctx, key)
        if existing:
            return _serialize(existing, mcp_ctx) | {"created": False}
        raise
    return _serialize(locked, mcp_ctx) | {"created": False, "replaced": True}


@agent_tool(feature="sessions", strict_args=True)
def withdraw_session_update(ctx, mcp_ctx: Context, update_id: int) -> dict[str, Any]:
    """Withdraw your own pending table update. Only the connection that sent it can.

    A GM sees the update as withdrawn and has nothing to decide. To change it instead, call
    `propose_session_update` with replace true.
    """
    with transaction.atomic():
        update = (
            TableUpdate.objects.for_club(ctx.club)
            .select_for_update()
            .select_related("table__session__club", "table__gm")
            .filter(
                pk=update_id,
                connection=ctx.connection,
                status=TableUpdate.Status.PENDING,
            )
            .first()
        )
        if update is None:
            raise ToolError(f"No pending update with id {update_id} from this connection.")
        update.status = TableUpdate.Status.WITHDRAWN
        update.decided_at = timezone.now()
        update.note = "Withdrawn by the agent."
        update.save(update_fields=["status", "decided_at", "note"])
    return _serialize(update, mcp_ctx)


@agent_tool(feature="sessions", strict_args=True)
def propose_session_update(
    ctx,
    mcp_ctx: Context,
    session_id: int,
    idempotency_key: str,
    played: list[int],
    characters: list[SessionCharacterLine] | None = None,
    recap: str = "",
    table_id: int | None = None,
    replace: bool = False,
    parcels: list[int] | None = None,
    splits: list[ParcelSplit] | None = None,
    locations: list[int] | None = None,
    credit_kind: str | None = None,
    visited_tiles: list[VisitedTile] | None = None,
) -> dict[str, Any]:
    """Propose one table's whole update for a session. Nothing applies until a GM confirms it.

    `played` lists the ids of the characters who played. `characters` gives xp, points,
    coins_cp and catalogue items per character; each must be in `played`. `recap` is the
    table's recap. Leave `table_id` out for your own table, else the club table. A table has
    one pending update at a time. To change your own pending update, send the new one with
    `replace` true and a new idempotency_key: the update keeps its id and the result has
    replaced true. You cannot replace an update from another connection or from the site.
    To drop it, use `withdraw_session_update`. If a GM sent an update back, read `note`, then
    send a new update with a new idempotency_key. A repeat idempotency_key on this connection
    returns the first update with created false. A guest GM's update needs a real GM and cannot
    reward the guest's own character. For proposed or enchanted items use `propose_awards`.
    `parcels` lists ids of one-time "each" loot parcels the table gave out. `splits` divides a
    shared parcel: [{"parcel_id", "shares": [{"character_id", "coins_cp", "items"}]}]. The
    shares must fit in the parcel, and a guest GM cannot share to their own character.
    A guest GM gets parcel ids from the club GM.
    `locations` lists map location ids to credit to everyone who played after GM approval.
    Use `credit_kind` discovered (default) or explored. Crediting a location also records a
    visit on its tile. `visited_tiles` lists up to 50 tiles, [{"map_id", "q", "r"}], the table
    visited. After GM approval each character who played gets a visit on each tile. Visits
    that exist are skipped, and undoing the wrap-up keeps them. The map must be on.
    Example: played=[3, 4], characters=[{"character_id": 3, "xp": 150, "coins_cp": 2000,
    "items": [{"item_id": 9, "quantity": 1}]}].
    Units: coins are in copper: 10 cp = 1 sp, 10 sp = 1 gp, 10 gp = 1 pp.
    An unknown argument is refused.
    """
    key = (idempotency_key or "").strip()
    if not key or len(key) > MAX_IDEMPOTENCY_KEY:
        raise ToolError(
            f"idempotency_key is required and at most {MAX_IDEMPOTENCY_KEY} characters."
        )
    existing = _existing(ctx, key)
    if existing:
        return _serialize(existing, mcp_ctx) | {"created": False}

    session = PlaySession.objects.for_club(ctx.club).filter(pk=session_id).first()
    if session is None:
        raise ToolError(f"No session with id {session_id} in this club.")
    if session.cancelled:
        raise ToolError(f"Session {session.pk} is canceled.")
    if session.starts_at > timezone.now():
        raise ToolError(
            f"Session {session.pk} has not started yet. Send the update after it starts."
        )
    table = _resolve_table(ctx, session, table_id)
    if not can_run_table(ctx.user, table):
        raise ToolError(f"You cannot run {table.label} in this session.")
    if table_state(table) == DONE:
        raise ToolError(f"{table.label} is already wrapped up. Undo its wrap-up on the site first.")
    pending = _pending(table)
    if pending and not replace:
        raise _pending_error(table, pending)
    if pending and pending.connection_id != ctx.connection.pk:
        raise _foreign_error(table, pending)

    lines = characters or []
    if len(lines) > MAX_LINES:
        raise ToolError(f"An update has at most {MAX_LINES} character lines.")
    if len(recap) > MAX_RECAP:
        raise ToolError(f"recap is over {MAX_RECAP} characters.")
    numbers = [ln.xp for ln in lines] + [ln.points for ln in lines] + [ln.coins_cp for ln in lines]
    numbers += [i.quantity for ln in lines for i in ln.items]
    shares = [s for sp in splits or [] for s in sp.shares]
    numbers += [s.coins_cp for s in shares] + [i.quantity for s in shares for i in s.items]
    if any(n is not None and n > MAX_INT for n in numbers):
        raise ToolError(f"Every amount and quantity is at most {MAX_INT}.")

    payload = {
        "played": played,
        "characters": [ln.model_dump(exclude_none=True) for ln in lines],
        "recap": recap,
    }
    if locations is not None:
        payload["locations"] = locations
    if credit_kind is not None:
        payload["credit_kind"] = credit_kind
    if visited_tiles is not None:
        payload["visited_tiles"] = [t.model_dump() for t in visited_tiles]
    if parcels:
        payload["parcels"] = parcels
    if splits:
        payload["splits"] = [sp.model_dump(exclude_none=True) for sp in splits]
    try:
        cleaned = validate_payload(payload, table, ctx.user)
    except PayloadError as exc:
        raise ToolError("; ".join(exc.errors)) from None

    if pending:
        return _replace_pending(ctx, mcp_ctx, table, pending, key, cleaned)
    try:
        with transaction.atomic():
            update = TableUpdate.objects.create(
                table=table,
                source=TableUpdate.Source.AGENT,
                proposed_by=ctx.user,
                connection=ctx.connection,
                idempotency_key=key,
                payload=cleaned,
                status=TableUpdate.Status.PENDING,
            )
    except IntegrityError:
        existing = _existing(ctx, key)
        if existing:
            return _serialize(existing, mcp_ctx) | {"created": False}
        pending = _pending(table)
        if pending is None:
            raise
        raise _pending_error(table, pending) from None
    return _serialize(update, mcp_ctx) | {"created": True}
