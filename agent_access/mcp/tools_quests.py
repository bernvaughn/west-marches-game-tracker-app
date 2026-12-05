"""Agent tools: read quests and propose create/update/retire.

A proposal never changes a Quest. A club admin must approve it first.
"""

from typing import Any

from django.db import transaction
from django.urls import NoReverseMatch, reverse
from mcp.server.mcpserver import Context

from agent_access.change_kinds import ChangeInvalid
from agent_access.mcp.limits import (
    MAX_DESCRIPTION,
    MAX_IDEMPOTENCY_KEY,
    MAX_NAME,
    MAX_NOTE,
    MAX_PENDING_PER_CONNECTION,
)
from agent_access.models import ProposedChange
from agent_access.services import changes as changes_service
from agent_access.services.pending import (
    PendingCapExceeded,
    check_pending_cap,
    find_by_idempotency_key,
)
from quests.models import Quest

from .server import ToolError, agent_tool
from .tools_downtime import _serialize_change

COIN_UNIT_SENTENCE = (
    "Coin amounts are in copper: 10 cp = 1 sp, 10 sp = 1 gp, 10 gp = 1 pp, so 5 sp is 50."
)


def _review_url(mcp_ctx: Context, club, change: ProposedChange) -> str:
    """Return the review URL for a proposed change, or empty string if not found."""
    try:
        path = reverse(
            "agent_access:change_detail", kwargs={"club_slug": club.slug, "pk": change.pk}
        )
    except NoReverseMatch:
        return ""
    try:
        base = str(mcp_ctx.request_context.request.base_url).rstrip("/")
    except AttributeError:
        return path
    return base + path


@agent_tool(read_only=True)
def list_quests(ctx, search: str = "", status: str = "all", limit: int = 25) -> dict[str, Any]:
    """List quests in this club.

    `search` is a case-insensitive match on name or description; an empty
    search returns every quest. `status` filters by "live", "upcoming",
    "ended", or "all" (default: "all"). `limit` is clamped to 1..100
    (default 25). Only this club's quests are returned.
    Each row has `id`, `name`, `description`, `start_date`, `end_date`,
    `status` ("live", "upcoming", or "ended"), `max_completions`,
    `max_per_character`, and `completions_count`.

    Coin amounts are in copper: 10 cp = 1 sp, 10 sp = 1 gp, 10 gp = 1 pp,
    so 5 sp is 50.
    """
    from django.db.models import Count, Q
    from django.utils import timezone

    limit = max(1, min(int(limit), 100))
    today = timezone.localdate()
    qs = Quest.objects.for_club(ctx.club).annotate(completions_count=Count("completions"))
    import sys

    print(
        f"DEBUG list_quests: club={ctx.club}, status={status}, qs count before filter={qs.count()}",
        file=sys.stderr,
    )
    search = (search or "").strip()
    if search:
        qs = qs.filter(Q(name__icontains=search) | Q(description__icontains=search))
    status = (status or "all").strip().lower()
    print(
        f"DEBUG list_quests: status after processing={status}, qs count={qs.count()}",
        file=sys.stderr,
    )
    if status == "live":
        qs = qs.filter(
            (Q(start_date__isnull=True) | Q(start_date__lte=today))
            & (Q(end_date__isnull=True) | Q(end_date__gte=today))
        )
    elif status == "upcoming":
        qs = qs.filter(start_date__isnull=False, start_date__gt=today)
    elif status == "ended":
        qs = qs.filter(end_date__isnull=False, end_date__lt=today)
    elif status != "all":
        raise ToolError(f"Unknown status '{status}'. Use 'live', 'upcoming', 'ended', or 'all'.")
    return {
        "quests": [
            {
                "id": q.pk,
                "name": q.name,
                "description": q.description,
                "start_date": q.start_date.isoformat() if q.start_date else None,
                "end_date": q.end_date.isoformat() if q.end_date else None,
                "status": q.status_on(today),
                "max_completions": q.max_completions,
                "max_per_character": q.max_per_character,
                "completions_count": q.completions_count,
            }
            for q in qs.order_by("name", "pk")[:limit]
        ],
        "limit": limit,
    }


@agent_tool(read_only=True)
def get_quest(ctx, quest_id: int) -> dict[str, Any]:
    """Get a single quest by ID with its requirements and rewards.

    `quest_id` must belong to this club. Returns the quest details plus
    `requirements` (list of {item_id, item_name, quantity}), `rewards`
    (list of {item_id, item_name, quantity, coins}), `completions_count`,
    and `character_completions` ({character_id: count}).

    Coin amounts are in copper: 10 cp = 1 sp, 10 sp = 1 gp, 10 gp = 1 pp,
    so 5 sp is 50.
    """
    from django.db.models import Count
    from django.utils import timezone

    try:
        quest = Quest.objects.for_club(ctx.club).get(pk=quest_id)
    except Quest.DoesNotExist:
        raise ToolError(f"No quest with id {quest_id} in this club.") from None
    today = timezone.localdate()
    character_completions = {
        str(row["character_id"]): row["count"]
        for row in quest.completions.values("character_id")
        .annotate(count=Count("id"))
        .order_by("character_id")
    }
    return {
        "id": quest.pk,
        "name": quest.name,
        "description": quest.description,
        "start_date": quest.start_date.isoformat() if quest.start_date else None,
        "end_date": quest.end_date.isoformat() if quest.end_date else None,
        "status": quest.status_on(today),
        "max_completions": quest.max_completions,
        "max_per_character": quest.max_per_character,
        "requirements": [
            {
                "item_id": r.item_id,
                "item_name": r.item.name,
                "quantity": r.quantity,
            }
            for r in quest.requirements.select_related("item").order_by("id")
        ],
        "rewards": [
            {
                "item_id": r.item_id,
                "item_name": r.item.name if r.item else None,
                "quantity": r.quantity,
                "coins": r.coins,
            }
            for r in quest.rewards.select_related("item").order_by("id")
        ],
        "completions_count": quest.completions.count(),
        "character_completions": character_completions,
    }


@agent_tool
def propose_quest(
    ctx,
    mcp_ctx: Context,
    name: str = "",
    description: str = "",
    start_date: str | None = None,
    end_date: str | None = None,
    max_completions: int | None = None,
    max_per_character: int | None = None,
    requirements: list[dict] | None = None,
    rewards: list[dict] | None = None,
    note: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Propose a new quest. It is not usable until a club admin approves it.

    Never creates a quest; a club admin must approve it first.

    Refused if an open quest in this club already has this name (case-insensitive).
    An open quest is one with no end date, or an end date on or after today.
    If you already proposed this name and it is still pending, that proposal is
    returned with created: false. The same applies if you repeat the same
    idempotency key.

    `requirements` is a list of {"item_id" (or "item_ref"), "quantity" (>= 1)}.
    At least one requirement is required. Each item can appear only once.
    `rewards` is a list of {"item_id" (or "item_ref"), "quantity" (>= 1), "coins" (>= 0)}.
    Each reward row needs an item (with quantity >= 1) or coins >= 1.
    At least one reward is required.

    `item_ref` is a temporary id (e.g., "$sword") that resolves to an item created
    earlier in the same bundle. Outside a bundle, only `item_id` works.

    Limits: name 200 chars, description 5000 chars, note 2000 chars.
    At most 20 pending quest_create proposals per connection.

    Coin amounts are in copper: 10 cp = 1 sp, 10 sp = 1 gp, 10 gp = 1 pp,
    so 5 sp is 50.
    """
    name = (name or "").strip()
    if not name:
        raise ToolError("name is required.")
    if len(name) > MAX_NAME:
        raise ToolError(f"name must be at most {MAX_NAME} characters.")
    if len(description or "") > MAX_DESCRIPTION:
        raise ToolError(f"description must be at most {MAX_DESCRIPTION} characters.")
    if len(note or "") > MAX_NOTE:
        raise ToolError(f"note must be at most {MAX_NOTE} characters.")
    if idempotency_key and len(idempotency_key) > MAX_IDEMPOTENCY_KEY:
        raise ToolError("idempotency_key must be at most 200 characters.")
    if max_completions is not None:
        try:
            max_completions = int(max_completions)
        except (TypeError, ValueError) as err:
            raise ToolError("max_completions must be a whole number.") from err
    if max_per_character is not None:
        try:
            max_per_character = int(max_per_character)
        except (TypeError, ValueError) as err:
            raise ToolError("max_per_character must be a whole number.") from err

    raw = {"name": name}
    if description:
        raw["description"] = description
    if start_date:
        raw["start_date"] = start_date
    if end_date:
        raw["end_date"] = end_date
    if max_completions is not None:
        raw["max_completions"] = max_completions
    if max_per_character is not None:
        raw["max_per_character"] = max_per_character
    if requirements is not None:
        raw["requirements"] = requirements
    if rewards is not None:
        raw["rewards"] = rewards

    club = ctx.club
    connection = ctx.connection

    with transaction.atomic():
        # 1. Idempotency key lookup
        existing = find_by_idempotency_key(connection, idempotency_key)
        if existing:
            return _serialize_change(existing, mcp_ctx) | {"created": False}

        # 2. Pending-name check (case-insensitive)
        pending_changes = ProposedChange.objects.for_club(club).filter(
            connection=connection,
            kind="quest_create",
            status=ProposedChange.Status.PENDING,
        )
        for pending in pending_changes:
            if pending.payload.get("name", "").strip().casefold() == name.casefold():
                return _serialize_change(pending, mcp_ctx) | {"created": False}

        # 3. Limit: at most MAX_PENDING_PER_CONNECTION pending quest_create proposals
        try:
            check_pending_cap(
                connection,
                "quest_create",
                "quest",
                MAX_PENDING_PER_CONNECTION,
            )
        except PendingCapExceeded as exc:
            raise ToolError(exc.message) from exc

        # 4. Propose the change
        try:
            change, created = changes_service.propose(
                connection,
                "quest_create",
                raw,
                note=note,
                idempotency_key=idempotency_key,
            )
        except ChangeInvalid as exc:
            errors = getattr(exc, "errors", {})
            if errors:
                msg = "; ".join(f"{k}: {v}" for k, v in errors.items())
                raise ToolError(f"{exc}: {msg}") from exc
            raise ToolError(str(exc)) from exc

    return _serialize_change(change, mcp_ctx) | {"created": created}


@agent_tool
def propose_quest_update(
    ctx,
    mcp_ctx: Context,
    name: str = "",
    description: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    max_completions: int | None = None,
    max_per_character: int | None = None,
    requirements: list[dict] | None = None,
    rewards: list[dict] | None = None,
    note: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Change named fields of one quest.

    Identifies the quest by name (case-insensitive). At least one of
    description, start_date, end_date, max_completions, max_per_character,
    requirements or rewards must be provided.
    Nothing changes until a club admin approves it.

    `requirements` replaces the whole list when provided; omit it to leave
    the list unchanged. Each requirement is {"item_id" (or "item_ref"), "quantity" (>= 1)}.
    At least one requirement must remain.
    `rewards` replaces the whole list when provided; omit it to leave
    the list unchanged. Each reward is {"item_id" (or "item_ref"),
      "quantity" (>= 1), "coins" (>= 0)}.
    Each reward row needs an item (with quantity >= 1) or coins >= 1.
    At least one reward must remain.

    `item_ref` is a temporary id (e.g., "$sword") that resolves to an item created
    earlier in the same bundle. Outside a bundle, only `item_id` works.

    Refused if the quest changed since the proposal (stale) at approval time.

    Limits: name 200 chars, description 5000 chars, note 2000 chars.
    At most 20 pending quest_update proposals per connection.

    Coin amounts are in copper: 10 cp = 1 sp, 10 sp = 1 gp, 10 gp = 1 pp,
    so 5 sp is 50.
    """
    name = (name or "").strip()
    if not name:
        raise ToolError("name is required.")
    if len(name) > MAX_NAME:
        raise ToolError(f"name must be at most {MAX_NAME} characters.")
    if len(note or "") > MAX_NOTE:
        raise ToolError(f"note must be at most {MAX_NOTE} characters.")
    if idempotency_key and len(idempotency_key) > MAX_IDEMPOTENCY_KEY:
        raise ToolError("idempotency_key must be at most 200 characters.")
    if description is not None and len(description) > MAX_DESCRIPTION:
        raise ToolError(f"description must be at most {MAX_DESCRIPTION} characters.")
    if max_completions is not None:
        try:
            max_completions = int(max_completions)
        except (TypeError, ValueError) as err:
            raise ToolError("max_completions must be a whole number.") from err
    if max_per_character is not None:
        try:
            max_per_character = int(max_per_character)
        except (TypeError, ValueError) as err:
            raise ToolError("max_per_character must be a whole number.") from err

    raw = {"name": name}
    if description is not None:
        raw["description"] = description
    if start_date is not None:
        raw["start_date"] = start_date
    if end_date is not None:
        raw["end_date"] = end_date
    if max_completions is not None:
        raw["max_completions"] = max_completions
    if max_per_character is not None:
        raw["max_per_character"] = max_per_character
    if requirements is not None:
        raw["requirements"] = requirements
    if rewards is not None:
        raw["rewards"] = rewards

    if len(raw) == 1:
        raise ToolError(
            "At least one of description, start_date, end_date, "
            "max_completions, max_per_character, requirements or rewards "
            "must be provided."
        )

    club = ctx.club
    connection = ctx.connection

    with transaction.atomic():
        existing = find_by_idempotency_key(connection, idempotency_key)
        if existing:
            return _serialize_change(existing, mcp_ctx) | {"created": False}

        pending_changes = ProposedChange.objects.for_club(club).filter(
            connection=connection,
            kind="quest_update",
            status=ProposedChange.Status.PENDING,
        )
        for pending in pending_changes:
            if pending.payload.get("name", "").strip().casefold() == name.casefold():
                return _serialize_change(pending, mcp_ctx) | {"created": False}

        try:
            check_pending_cap(
                connection,
                "quest_update",
                "quest update",
                MAX_PENDING_PER_CONNECTION,
            )
        except PendingCapExceeded as exc:
            raise ToolError(exc.message) from exc

        try:
            change, created = changes_service.propose(
                connection,
                "quest_update",
                raw,
                note=note,
                idempotency_key=idempotency_key,
            )
        except ChangeInvalid as exc:
            errors = getattr(exc, "errors", {})
            if errors:
                msg = "; ".join(f"{k}: {v}" for k, v in errors.items())
                raise ToolError(f"{exc}: {msg}") from exc
            raise ToolError(str(exc)) from exc

    return _serialize_change(change, mcp_ctx) | {"created": created}


@agent_tool
def propose_quest_retire(
    ctx,
    mcp_ctx: Context,
    name: str = "",
    end_date: str | None = None,
    note: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Retire a quest by setting its end date (defaults to today).

    Never deletes a quest. Nothing changes until a club admin approves it.

    Identifies the quest by name (case-insensitive). Refused if the quest's
    end date changed since the proposal (stale) at approval time.

    Limits: name 200 chars, note 2000 chars.
    At most 20 pending quest_retire proposals per connection.

    Coin amounts are in copper: 10 cp = 1 sp, 10 sp = 1 gp, 10 gp = 1 pp,
    so 5 sp is 50.
    """
    name = (name or "").strip()
    if not name:
        raise ToolError("name is required.")
    if len(name) > MAX_NAME:
        raise ToolError(f"name must be at most {MAX_NAME} characters.")
    if len(note or "") > MAX_NOTE:
        raise ToolError(f"note must be at most {MAX_NOTE} characters.")
    if idempotency_key and len(idempotency_key) > MAX_IDEMPOTENCY_KEY:
        raise ToolError("idempotency_key must be at most 200 characters.")

    raw = {"name": name}
    if end_date is not None:
        raw["end_date"] = end_date

    club = ctx.club
    connection = ctx.connection

    with transaction.atomic():
        existing = find_by_idempotency_key(connection, idempotency_key)
        if existing:
            return _serialize_change(existing, mcp_ctx) | {"created": False}

        pending_changes = ProposedChange.objects.for_club(club).filter(
            connection=connection,
            kind="quest_retire",
            status=ProposedChange.Status.PENDING,
        )
        for pending in pending_changes:
            if pending.payload.get("name", "").strip().casefold() == name.casefold():
                return _serialize_change(pending, mcp_ctx) | {"created": False}

        try:
            check_pending_cap(
                connection,
                "quest_retire",
                "quest retire",
                MAX_PENDING_PER_CONNECTION,
            )
        except PendingCapExceeded as exc:
            raise ToolError(exc.message) from exc

        try:
            change, created = changes_service.propose(
                connection,
                "quest_retire",
                raw,
                note=note,
                idempotency_key=idempotency_key,
            )
        except ChangeInvalid as exc:
            errors = getattr(exc, "errors", {})
            if errors:
                msg = "; ".join(f"{k}: {v}" for k, v in errors.items())
                raise ToolError(f"{exc}: {msg}") from exc
            raise ToolError(str(exc)) from exc

    return _serialize_change(change, mcp_ctx) | {"created": created}
