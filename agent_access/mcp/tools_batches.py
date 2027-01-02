"""Agent tools: propose award batches and check their status.

These tools only write proposals. They never touch the ledger.
"""

from datetime import date as date_type
from typing import Any

from django.db import IntegrityError, transaction
from django.db.models import Count
from mcp.server.mcpserver import Context
from pydantic import BaseModel, Field

from agent_access.mcp.limits import LIST_STATUS_ALL, MAX_IDEMPOTENCY_KEY, MAX_INT
from agent_access.mcp.paging import paginate
from agent_access.models import ProposedBatch, ProposedItem, ProposedLine
from agent_access.previews import COIN_UNIT_SENTENCE
from items.enchanting import eligible_for
from items.models import Enchantment, Item
from ledger.coins import format_coins
from play_sessions.core import club_today
from player_characters.models import Character

from ._common import absolute_url
from .server import ToolError, agent_tool
from .tools_lookup import character_status

MAX_LINES = 200
MAX_KEY = MAX_IDEMPOTENCY_KEY
MAX_NOTE = 1000
MAX_SOURCE_NOTES = 20000


class AwardLine(BaseModel):
    character_id: int = Field(description="Id of the character who receives the award.")
    item_id: int | None = Field(None, description="Id of a catalogue item. Use one amount kind.")
    proposed_item_id: int | None = Field(
        None, description="Id of an item you proposed that is not yet approved. One amount kind."
    )
    coins_cp: int | None = Field(
        None,
        description=(
            f"Coins in copper pieces (cp), from 1 to {MAX_INT}. "
            + COIN_UNIT_SENTENCE
            + " One amount kind."
        ),
    )
    base_item_id: int | None = Field(
        None,
        description=(
            "Id of a base catalogue item to enchant. Needs enchantment_id. The enchanted item "
            "is made when a game master confirms. One amount kind."
        ),
    )
    enchantment_id: int | None = Field(
        None, description="Id of the enchantment to apply to base_item_id."
    )
    enchantment_choice: str = Field(
        "", description="The enchantment's choice, when it has choices. Else leave empty."
    )
    quantity: int | None = Field(
        None, description=f"How many items, from 1 to {MAX_INT}. Items only. Default 1."
    )
    note: str = Field("", description="Short reason for this line, up to 1000 characters.")
    date: str | None = Field(None, description="ISO date YYYY-MM-DD. Default is the batch date.")


def _parse_date(value, where):
    try:
        return date_type.fromisoformat(value)
    except (TypeError, ValueError):
        raise ToolError(f"{where}: date must be ISO YYYY-MM-DD.") from None


# Award line kind -> feature key that gates the line kind.
# Empty today: item, proposed_item and coins_cp lines are always on.
# When a downtime_points award line ships, add one row here, e.g.
#     "downtime_points": "downtime",
# and nothing else in this file changes.
LINE_FEATURES: dict[str, str | None] = {}


def _line_kind(ln: AwardLine) -> str | None:
    """Return the amount kind of an award line, or None when it has none yet."""
    if ln.item_id is not None:
        return "item"
    if ln.proposed_item_id is not None:
        return "proposed_item"
    if ln.coins_cp is not None:
        return "coins"
    if ln.base_item_id is not None:
        return "enchanted_item"
    return None


def _check_enchanted(base, enchantment, choice, where):
    """Check an enchanted line the way the service does; return the canonical choice.

    The messages match ``get_or_create_generated_item``; a test pins them.
    """
    if base.retired:
        raise ToolError(f"{where}: {base.name} is retired, so it cannot be enchanted for new use.")
    if enchantment.retired:
        raise ToolError(
            f"{where}: {enchantment.name_pattern} is retired, so it cannot make new items."
        )
    choices = enchantment.choices or []
    if choices:
        if not choice.strip():
            label = enchantment.choice_label or "choice"
            raise ToolError(
                f"{where}: {enchantment.name_pattern} needs a {label}: one of {', '.join(choices)}."
            )
        canonical = next((c for c in choices if c.lower() == choice.strip().lower()), None)
        if canonical is None:
            raise ToolError(
                f"{where}: {choice!r} is not a valid choice for {enchantment.name_pattern}; "
                f"pick one of: {', '.join(choices)}."
            )
        choice = canonical
    elif choice.strip():
        raise ToolError(f"{where}: {enchantment.name_pattern} has no choices.")
    else:
        choice = ""
    reasons = eligible_for(base, enchantment)
    if reasons:
        raise ToolError(f"{where}: {'; '.join(reasons)}")
    return choice


def _refuse_off_award_lines(club, lines) -> None:
    """Refuse award lines whose feature is off for the club.

    Reports every offending line at once, with its line number and the
    feature name. Raises ToolError; nothing else in the batch is touched.
    """
    from agent_access.change_kinds import feature_off_message

    refused = []
    for n, ln in enumerate(lines, start=1):
        kind = _line_kind(ln)
        if kind is None:
            continue
        feature = LINE_FEATURES.get(kind)
        if feature is None:
            continue  # no toggle for this line kind: always on
        message = feature_off_message(club, feature)
        if message is not None:
            refused.append(f"Line {n}: {message}")
    if refused:
        raise ToolError("; ".join(refused))


def _serialize(batch, mcp_ctx):
    lines = batch.lines.select_related(
        "character", "item", "proposed_item", "enchantment"
    ).order_by("pk")
    warnings = []
    lines_data = []
    for n, line in enumerate(lines, start=1):
        char_status = character_status(line.character)
        is_archived = line.character.is_archived
        enchanted = line.enchantment_id is not None
        lines_data.append(
            {
                "line": n,
                "id": line.pk,
                "character_id": line.character_id,
                "character_name": line.character.name,
                "character_status": char_status,
                "character_archived": is_archived,
                "item_id": None if enchanted else line.item_id,
                "base_item_id": line.item_id if enchanted else None,
                "enchantment_id": line.enchantment_id,
                "enchantment_choice": line.enchantment_choice,
                "item_name": (
                    line.result_name if enchanted else (line.item.name if line.item else None)
                ),
                "proposed_item_id": line.proposed_item_id,
                "proposed_item_name": line.proposed_item.name if line.proposed_item else None,
                "quantity": line.quantity,
                "coins_cp": line.coins,
                "coins": format_coins(line.coins) if line.coins else "",
                "coins_formatted": format_coins(line.coins) if line.coins else "",
                "note": line.note,
                "date": line.date.isoformat() if line.date else None,
            }
        )
        if is_archived:
            warnings.append(
                f"Line {n}: {line.character.name} is archived. "
                f"A game master must fix or confirm it."
            )
    return {
        "batch_id": batch.pk,
        "status": batch.status,
        "date": batch.date.isoformat(),
        "review_url": absolute_url(mcp_ctx, "agent_access:batch_detail", batch.club, batch.pk),
        "warnings": warnings,
        "lines": lines_data,
    }


def _existing(ctx, key):
    return (
        ProposedBatch.objects.for_club(ctx.club)
        .select_related("club")
        .filter(connection=ctx.connection, idempotency_key=key)
        .first()
    )


@agent_tool
def propose_awards(
    ctx,
    mcp_ctx: Context,
    idempotency_key: str,
    lines: list[AwardLine],
    date: str | None = None,
    source_notes: str = "",
) -> dict[str, Any]:
    """Propose a batch of awards. Nothing is applied until a game master confirms it on the site.

    Each line has a character_id and exactly one of item_id, proposed_item_id, coins_cp,
    or base_item_id with enchantment_id (and enchantment_choice when the enchantment has
    choices). An enchanted item is made when a game master confirms. Amounts must be greater
    than zero. If you send an idempotency_key you used before on this connection, the
    existing batch comes back unchanged with created false. If any line is invalid, the
    whole batch is rejected.

    Archived characters can be named in a line; they are included in the proposal but flagged
    with a warning in the response's `warnings` list. The batch will be held back on the
    review page until the game master either fixes the line (changes the character or removes
    it) or explicitly confirms the archived lines.

    Units: Coin amounts are in copper: 10 cp = 1 sp, 10 sp = 1 gp, 10 gp = 1 pp, so 5 sp is 50.

    Call list_batches to find your batches later.
    """
    key = (idempotency_key or "").strip()
    if not key or len(key) > MAX_KEY:
        raise ToolError(f"idempotency_key is required and at most {MAX_KEY} characters.")
    existing = _existing(ctx, key)
    if existing:
        return _serialize(existing, mcp_ctx) | {"created": False}

    if len(source_notes) > MAX_SOURCE_NOTES:
        raise ToolError(f"source_notes is over {MAX_SOURCE_NOTES} characters.")
    batch_date = _parse_date(date, "Batch") if date is not None else club_today(ctx.club)
    if not lines:
        raise ToolError("lines must not be empty.")
    if len(lines) > MAX_LINES:
        raise ToolError(f"A batch has at most {MAX_LINES} lines.")

    # Refuse award lines of an off feature before anything is created.
    _refuse_off_award_lines(ctx.club, lines)

    characters = (
        Character.objects.for_club(ctx.club).present().in_bulk({ln.character_id for ln in lines})
    )
    items = Item.objects.for_club(ctx.club).in_bulk(
        {x for ln in lines for x in (ln.item_id, ln.base_item_id) if x is not None}
    )
    enchantments = Enchantment.objects.for_club(ctx.club).in_bulk(
        {ln.enchantment_id for ln in lines if ln.enchantment_id is not None}
    )
    proposed = ProposedItem.objects.for_club(ctx.club).in_bulk(
        {ln.proposed_item_id for ln in lines if ln.proposed_item_id is not None}
    )

    rows = []
    for n, ln in enumerate(lines, start=1):
        where = f"Line {n}"
        kinds = [
            x is not None for x in (ln.item_id, ln.proposed_item_id, ln.coins_cp, ln.base_item_id)
        ]
        if sum(kinds) != 1:
            raise ToolError(
                f"{where}: give exactly one of item_id, proposed_item_id, coins_cp or base_item_id."
            )
        if ln.base_item_id is None and (ln.enchantment_id is not None or ln.enchantment_choice):
            raise ToolError(f"{where}: enchantment_id and enchantment_choice need base_item_id.")
        if ln.base_item_id is not None and ln.enchantment_id is None:
            raise ToolError(f"{where}: base_item_id needs enchantment_id.")
        if ln.character_id not in characters:
            raise ToolError(f"{where}: character {ln.character_id} not found.")
        if len(ln.note) > MAX_NOTE:
            raise ToolError(f"{where}: note is over {MAX_NOTE} characters.")
        line_date = _parse_date(ln.date, where) if ln.date is not None else None
        quantity = coins = 0
        choice = ""
        if ln.coins_cp is not None:
            if ln.quantity is not None:
                raise ToolError(f"{where}: quantity applies to items only.")
            if ln.coins_cp <= 0:
                raise ToolError(f"{where}: coins_cp must be greater than zero.")
            if ln.coins_cp > MAX_INT:
                raise ToolError(f"{where}: coins_cp must be at most {MAX_INT}.")
            coins = ln.coins_cp
        else:
            quantity = 1 if ln.quantity is None else ln.quantity
            if quantity <= 0:
                raise ToolError(f"{where}: quantity must be greater than zero.")
            if quantity > MAX_INT:
                raise ToolError(f"{where}: quantity must be at most {MAX_INT}.")
            if ln.base_item_id is not None:
                base = items.get(ln.base_item_id)
                if base is None:
                    raise ToolError(f"{where}: item {ln.base_item_id} not found.")
                enchantment = enchantments.get(ln.enchantment_id)
                if enchantment is None:
                    raise ToolError(f"{where}: enchantment {ln.enchantment_id} not found.")
                choice = _check_enchanted(base, enchantment, ln.enchantment_choice, where)
            elif ln.item_id is not None:
                item = items.get(ln.item_id)
                if item is None:
                    raise ToolError(f"{where}: item {ln.item_id} not found.")
                if item.retired:
                    raise ToolError(f"{where}: item {ln.item_id} is retired.")
            else:
                pitem = proposed.get(ln.proposed_item_id)
                if pitem is None:
                    raise ToolError(f"{where}: proposed item {ln.proposed_item_id} not found.")
                if pitem.status == ProposedItem.Status.REJECTED:
                    raise ToolError(f"{where}: proposed item {ln.proposed_item_id} was rejected.")
        rows.append((ln, quantity, coins, line_date, choice))

    try:
        with transaction.atomic():
            batch = ProposedBatch.objects.create(
                club=ctx.club,
                connection=ctx.connection,
                user=ctx.user,
                date=batch_date,
                idempotency_key=key,
                source_notes=source_notes,
                status=ProposedBatch.Status.PENDING,
            )
            ProposedLine.objects.bulk_create(
                ProposedLine(
                    batch=batch,
                    character_id=ln.character_id,
                    item_id=ln.item_id if ln.base_item_id is None else ln.base_item_id,
                    enchantment_id=ln.enchantment_id,
                    enchantment_choice=choice,
                    proposed_item_id=ln.proposed_item_id,
                    quantity=quantity,
                    coins=coins,
                    note=ln.note,
                    date=line_date,
                )
                for ln, quantity, coins, line_date, choice in rows
            )
    except IntegrityError:
        existing = _existing(ctx, key)
        if existing is None:
            raise
        return _serialize(existing, mcp_ctx) | {"created": False}
    return _serialize(batch, mcp_ctx) | {"created": True}


@agent_tool(read_only=True)
def get_batch(ctx, mcp_ctx: Context, batch_id: int) -> dict[str, Any]:
    """Show the status and lines of a proposed batch in this club."""
    batch = (
        ProposedBatch.objects.for_club(ctx.club).select_related("club").filter(pk=batch_id).first()
    )
    if batch is None:
        raise ToolError(f"Batch {batch_id} not found.")
    return _serialize(batch, mcp_ctx) | {
        "confirmed_at": batch.confirmed_at.isoformat() if batch.confirmed_at else None,
        "reversed_at": batch.reversed_at.isoformat() if batch.reversed_at else None,
    }


BATCH_STATUSES = set(ProposedBatch.Status.values) | {LIST_STATUS_ALL}


@agent_tool(read_only=True)
def list_batches(
    ctx, mcp_ctx: Context, status: str = "pending", limit: int = 25, offset: int = 0
) -> dict[str, Any]:
    """List the award batches this connection proposed, newest first.

    Only batches from this agent connection in this club are returned. Other
    connections and other clubs are never included. Use it to find a batch id
    before you propose the same awards again.

    `status`: pending, confirmed, discarded, reversed, or all (default: pending).
    `limit`: maximum rows, clamped to 1..100 (default: 25). `offset` defaults to 0.
    The result has `batches`, `status`, `total`, `has_more`, `offset` and `limit`.

    Each row has batch_id, status, date, idempotency_key, line_count, created,
    confirmed_at, reversed_at and review_url. Rows have no lines or notes.
    Call get_batch(batch_id) for the lines.
    """
    if status not in BATCH_STATUSES:
        raise ToolError(f"status must be one of: {', '.join(sorted(BATCH_STATUSES))}.")
    qs = (
        ProposedBatch.objects.for_club(ctx.club)
        .select_related("club")
        .filter(connection=ctx.connection)
        .annotate(line_count=Count("lines"))
        .order_by("-created", "-pk")
    )
    if status != LIST_STATUS_ALL:
        qs = qs.filter(status=status)
    rows, meta = paginate(qs, limit, offset)

    def iso(value):
        return value.isoformat() if value else None

    return {
        "status": status,
        "batches": [
            {
                "batch_id": b.pk,
                "status": b.status,
                "date": b.date.isoformat(),
                "idempotency_key": b.idempotency_key,
                "line_count": b.line_count,
                "created": iso(b.created),
                "confirmed_at": iso(b.confirmed_at),
                "reversed_at": iso(b.reversed_at),
                "review_url": absolute_url(mcp_ctx, "agent_access:batch_detail", b.club, b.pk),
            }
            for b in rows
        ],
        **meta,
    }
