"""Agent tools: propose bundles of items, shops, stock, one action and
one quest approved in one step.

A bundle is a single proposal whose children (items, shops, stock, at most one
downtime action and at most one quest) are approved, rejected or undone together.
Nothing changes until a club admin approves it.
"""

from typing import Any

from django.urls import NoReverseMatch, reverse
from mcp.server.mcpserver import Context

from agent_access.change_kinds import ChangeInvalid
from agent_access.change_kinds.bundle import flat_to_children
from agent_access.change_kinds.bundle import propose_bundle as propose_bundle_svc
from agent_access.mcp.limits import (
    MAX_BUNDLE_CHILDREN,
    MAX_IDEMPOTENCY_KEY,
    MAX_NOTE,
)
from agent_access.models import ProposedChange
from agent_access.services.pending import PendingCapExceeded
from agent_access.similar_names import find_similar_item_names, format_similar_warning

from .server import ToolError, agent_tool
from .tools_downtime import _with_coins_formatted


def _review_url(mcp_ctx: Context, club, change: ProposedChange) -> str:
    """Return the review URL for a bundle, or empty string if not found."""
    try:
        path = reverse(
            "agent_access:bundle_detail", kwargs={"club_slug": club.slug, "pk": change.pk}
        )
    except NoReverseMatch:
        return ""
    try:
        base = str(mcp_ctx.request_context.request.base_url).rstrip("/")
    except AttributeError:
        return path
    return base + path


def _serialize_children(change: ProposedChange) -> list[dict[str, Any]]:
    children = []
    for child in change.children.order_by("id"):
        serialized = {
            "temp_id": child.temp_id,
            "kind": child.kind,
            "proposed_change_id": child.pk,
            "status": child.status,
        }
        payload = child.payload or {}
        # Downtime action children carry reward entries; show coins_formatted beside coins.
        entries = payload.get("entries")
        if isinstance(entries, list):
            serialized["entries"] = _with_coins_formatted({"entries": entries})["entries"]
        # Quest children carry rewards; show coins_formatted beside coins.
        rewards = payload.get("rewards")
        if isinstance(rewards, list):
            from ledger.coins import format_coins

            serialized["rewards"] = []
            for rew in rewards:
                rew_copy = dict(rew)
                coins = rew_copy.get("coins", 0)
                if coins:
                    rew_copy["coins_formatted"] = format_coins(coins)
                serialized["rewards"].append(rew_copy)
        children.append(serialized)
    return children


@agent_tool
def propose_bundle(
    ctx,
    mcp_ctx: Context,
    items: list[dict] | None = None,
    shops: list[dict] | None = None,
    stock: list[dict] | None = None,
    rotation: dict | None = None,
    action: dict | None = None,
    quest: dict | None = None,
    name: str = "",
    note: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Propose a bundle: items, shops, stock, at most one rotation, one
    downtime action and one quest approved in one step.

    Each item takes the ``propose_item`` fields plus a required ``temp_id``
    (for example ``$rope``). Each shop takes the ``propose_shop`` fields plus a
    required ``temp_id`` (for example ``$shop1``). Each stock entry takes:
    - ``shop_ref`` (temp id of a shop in this bundle) or ``shop_id`` (existing shop id)
    - ``lines``: list of stock lines, each with ``item_ref`` (temp id of an item
      in this bundle) or ``item_id`` (catalogue item id), plus optional
      ``bundle_units``, ``quantity``, ``sell_percent``, ``buy_percent``
    - optional ``temp_id`` (default ``$stock1``, ``$stock2``...)

    The rotation takes the ``propose_rotation`` fields plus an optional
    ``temp_id`` (default ``$rotation``). Its ``shops`` entries name bundle
    shops by ``shop_ref`` (temp id of a shop in this bundle) or ``shop_id``
    (existing shop id). The rotation waits for its shops: it can only be
    approved after the shops it lists are approved. A bundle may hold at most
    one rotation.

    The action takes the ``propose_downtime_action`` fields plus an optional
    ``temp_id`` (default ``$action``).

    The quest takes the ``propose_quest`` fields plus an optional
    ``temp_id`` (default ``$quest``). Quest requirement and reward items accept
    ``item_ref`` (temp id of an item in this bundle) in place of ``item_id``.
    A bundle may hold at most one quest.

    Children are created in order: items first, then shops, then stock, then
    the rotation, then the action, then the quest. An action's reward items and
    a container's slot options can reference earlier items via
    ``item_ref: "$temp_id"`` in place of ``item_id`` (for example
    ``entries[*].items[*].item_ref`` or ``slots[*].options[*].item_ref``).
    Stock lines reference their items via ``item_ref`` and their shop via
    ``shop_ref`` (or ``shop_id`` for an existing shop). Quest requirements and
    rewards reference items via ``item_ref``.

    Limits: 1 to 25 children total, note at most 2000 characters,
    idempotency_key at most 200 characters, at most 20 pending bundles per
    connection.

    A blank shop look color becomes parchment, a blank silhouette becomes
    hooded_trader, and a blank building becomes general_store.

    Units: item weight_lb in pounds, value_cp in copper; downtime cost in points,
    entry weight is relative chance; shop percents are percent (100 = 100%);
    quest reward coins in copper.
    Coin amounts are in copper: 5 gp = 500 cp, 1 pp = 1,000 cp.
    Each item accepts coins_min_cp, coins_max_cp, coins_round_cp (all in copper)
    for an optional coin range on a container.

    A similar item name only warns: it does not block proposing.

    Each shop also accepts optional start_date and end_date (ISO YYYY-MM-DD).
    When approved, a shop with a start_date gets a one-shop rotation named after
    it, open from start_date through end_date (inclusive). end_date requires
    start_date and must not be before it. With no dates, no rotation is made,
    so the shop will not show on the street or agenda until a rotation holds it.
    A shop with start_date or end_date must not also appear in the rotation's
    shops by shop_ref; the bundle is refused and the message names both.

    Coin amounts are in copper: 10 cp = 1 sp, 10 sp = 1 gp, 10 gp = 1 pp, so 5 sp is 50.
    """
    # Build flat dict and validate via shared helper
    flat = {}
    if items is not None:
        flat["items"] = items
    if shops is not None:
        flat["shops"] = shops
    if stock is not None:
        flat["stock"] = stock
    if rotation is not None:
        flat["rotation"] = rotation
    if action is not None:
        flat["action"] = action
    if quest is not None:
        flat["quest"] = quest

    try:
        children_raw = flat_to_children(flat)
    except ChangeInvalid as exc:
        raise ToolError(str(exc)) from exc

    if not children_raw:
        raise ToolError(
            "A bundle needs 1 or more children: provide items, shops, "
            "stock, a rotation, an action and/or a quest."
        )
    if len(children_raw) > MAX_BUNDLE_CHILDREN:
        raise ToolError(f"A bundle has at most {MAX_BUNDLE_CHILDREN} children.")
    if len(note or "") > MAX_NOTE:
        raise ToolError(f"note must be at most {MAX_NOTE} characters.")
    if idempotency_key and len(idempotency_key) > MAX_IDEMPOTENCY_KEY:
        raise ToolError("idempotency_key must be at most 200 characters.")

    connection = ctx.connection

    try:
        change, created = propose_bundle_svc(
            connection,
            children_raw,
            name=name,
            note=note,
            idempotency_key=idempotency_key,
        )
    except PendingCapExceeded as exc:
        raise ToolError(exc.message) from exc
    except ChangeInvalid as exc:
        errors = getattr(exc, "errors", {})
        if errors:
            msg = "; ".join(f"{k}: {v}" for k, v in errors.items())
            raise ToolError(f"{exc}: {msg}") from exc
        raise ToolError(str(exc)) from exc

    # Similar item names warnings for item_create children (never blocks)
    warnings = []
    similar_items = []
    club = connection.club
    exclude_ids = [child.pk for child in change.children.all()]
    for child_raw in children_raw:
        if child_raw.get("kind") != "item_create":
            continue
        child_name = child_raw.get("payload", {}).get("name", "")
        temp_id = child_raw.get("temp_id", "")
        if not child_name:
            continue
        matches = find_similar_item_names(
            club, child_name, exclude_change_ids=exclude_ids
        )
        if matches:
            warnings.append(f"{temp_id}: {format_similar_warning(matches)}")
            similar_items.append(
                {"temp_id": temp_id, "name": child_name, "matches": matches}
            )

    return _serialize(
        change, mcp_ctx, created=created, warnings=warnings, similar_items=similar_items
    )


def _serialize(
    change: ProposedChange,
    mcp_ctx: Context,
    created: bool,
    warnings=None,
    similar_items=None,
) -> dict[str, Any]:
    return {
        "proposed_change_id": change.pk,
        "kind": change.kind,
        "status": change.status,
        "created": created,
        "review_url": _review_url(mcp_ctx, change.club, change),
        "children": _serialize_children(change),
        "warnings": warnings or [],
        "similar_items": similar_items or [],
    }
