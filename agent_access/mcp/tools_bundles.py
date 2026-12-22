"""Agent tools: propose bundles of items, item updates and retires, shops,
stock, one action and one quest approved in one step.

A bundle is a single proposal whose children (new items, item updates, item
retires, shops, stock, at most one downtime action and at most one quest) are
approved, rejected or undone together. Nothing changes until a club admin
approves it.
"""

from typing import Any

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

from ._common import (
    absolute_url,
    change_invalid_to_tool_error,
    with_coins_formatted,
)
from .server import ToolError, agent_tool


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
            serialized["entries"] = with_coins_formatted({"entries": entries})["entries"]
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
    new_tags: list[dict] | None = None,
    character_options: list[dict] | None = None,
    subclasses: list[dict] | None = None,
    feats: list[dict] | None = None,
    features: list[dict] | None = None,
    spells: list[dict] | None = None,
    item_retires: list[dict] | None = None,
    item_updates: list[dict] | None = None,
    items: list[dict] | None = None,
    enchantment_retires: list[dict] | None = None,
    enchantment_updates: list[dict] | None = None,
    enchantments: list[dict] | None = None,
    enchanted_items: list[dict] | None = None,
    shops: list[dict] | None = None,
    stock: list[dict] | None = None,
    rotation: dict | None = None,
    action: dict | None = None,
    quest: dict | None = None,
    name: str = "",
    note: str = "",
    idempotency_key: str = "",
    starting_entries: list[dict] | None = None,
    goals: list[dict] | None = None,
) -> dict[str, Any]:
    """Propose items, shops, stock, rotations, actions, quests, starting equipment and
    new character options for approval in one bundle.

    Each ``new_tags`` entry takes a ``name`` (lower case) and an optional ``temp_id``
    (default ``$tag1``, ``$tag2``...). A tag that already exists, ignoring case, is
    refused. Item and enchantment children in the same bundle may use the new tag in
    ``tags`` and the enchantment tag lists. The tag is created first, approves before
    those children and is undone after them. One approval creates it once. In a
    native ``children`` list, put a ``tag_create`` child before the children that use it.

    Each ``character_options`` entry (club admin's connection only) takes a ``kind``
    (``character_option_create`` or ``character_option_update``), the fields of the
    matching ``propose_character_option`` tool and an optional ``temp_id`` (default
    ``$option1``, ``$option2``...). A ``starting_class_entry`` or
    ``starting_background_entry`` in the same bundle names the new class or
    background by its name, so the option need not exist first. Options are
    created first, approve before their entries and undo after them.

    Each ``spells`` entry (club admin's connection only) takes a ``kind``
    (``spell_create`` or ``spell_update``), the fields of ``propose_spell`` or
    ``propose_spell_update`` and an optional ``temp_id`` (default ``$spell1``...).
    A class named in ``classes`` must already exist.

    Each ``subclasses``, ``feats`` and ``features`` entry (club admin's connection
    only) takes a ``kind`` (``subclass_create`` or ``subclass_update``,
    ``feat_create`` or ``feat_update``, ``option_feature_create`` or
    ``option_feature_update``), the fields of the matching ``propose_subclass``,
    ``propose_feat`` or ``propose_option_feature`` tool and an optional ``temp_id``
    (default ``$subclass1``, ``$feat1``, ``$feature1``...). A ``subclass_create``
    entry may give ``class_ref`` (temp id of a ``character_option_create`` child with
    ``option_type`` ``classes``) in place of ``class_id``. An ``option_feature_create``
    entry may give ``source_ref`` in place of ``source_id``. Use the temp id of a new
    subclass, class, species or background in the bundle and match its ``source_type``.
    Give exactly one of the id and the ref. One approval creates the source first,
    then its features. Undo removes the features first. A subclass entry's own
    ``features`` list counts as part of that one child.
    A feature that points at a refused child is refused too.

    Each ``item_retires`` entry retires an existing catalogue item: it takes the
    ``propose_item_retire`` fields (``name``, optional ``replace_with``) plus an
    optional ``temp_id`` (default ``$retire1``, ``$retire2``...). In a bundle,
    ``replace_with`` may use ``item_ref`` (an ``items`` or ``enchanted_items``
    child), ``base_item_ref`` and ``enchantment_ref`` in place of the ids; the
    retire then runs after that child. The new item may not take the retired
    name. Undo is refused when the replacement was made in the same bundle.
    Each ``item_updates`` entry changes
    an existing item: it takes the ``propose_item_update`` fields (``name`` plus
    the fields to change, ``new_name`` to rename) plus an optional ``temp_id``
    (default ``$update1``, ``$update2``...).

    Each item takes the ``propose_item`` fields plus a required ``temp_id``
    (for example ``$rope``). Each shop takes the ``propose_shop`` fields plus a
    required ``temp_id`` (for example ``$shop1``). A shop may also carry an
    optional ``departments`` list: ordered club item tag names, same rules as
    ``propose_shop``. A shop may also carry ``buy_mode`` and ``buy_list`` as in
    ``propose_shop``; a buy list entry may use ``item_ref`` (temp id of an
    earlier new item) instead of ``item_id``, and the shop waits for that item.
    Stock entries cannot carry ``buy_mode`` or ``buy_list``: use
    ``propose_shop_stock`` for an existing shop. Each stock entry takes:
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
    ``temp_id`` (default ``$action``). An adventure accepts ``item_ref`` (temp id
    of an item in this bundle) in place of ``item_id`` in two places: a choice
    ``gate`` and an outcome reward item. Do not give ``item_id`` and ``item_ref``
    in the same object. Entries and outcome entries accept the optional ``flavour``
    (up to 200 characters).

    The quest takes the ``propose_quest`` fields plus an optional
    ``temp_id`` (default ``$quest``). Quest requirement and reward items accept
    ``item_ref`` (temp id of an item in this bundle) in place of ``item_id``.
    A bundle may hold at most one quest.

    Each ``goals`` entry takes the ``propose_goal`` fields (or, with ``kind``
    ``goal_update``, the ``propose_goal_update`` fields) plus an optional
    ``temp_id`` (default ``$goal1``, ``$goal2``...). ``item_needs[*]`` accepts
    ``item_ref`` in place of ``item_id``. Each ``planned_rewards`` entry has a
    ``kind`` (``shop``, ``quest``, ``downtime`` or ``location``) and points at its
    target by id or name, or by ``shop_ref``, ``quest_ref`` or ``downtime_action_ref``
    (the temp id of a shop, the quest or the action of this bundle). Give one of
    the id and the ref. The goal approves with the planned targets that it
    names by ref: one approval creates them, links them and keeps them hidden
    until the goal finishes. Approving such a target alone is refused. Undo
    frees them.

    Each ``starting_entries`` entry takes a ``kind``, the fields for that kind
    and an optional ``temp_id`` (default ``$starting1``, ``$starting2`` and so on).
    Choose ``starting_class_entry``, ``starting_class_entry_remove``,
    ``starting_background_entry``, ``starting_background_entry_remove``,
    ``starting_level_grant``, ``starting_level_remove``,
    ``starting_magic_entitlement`` or ``starting_magic_remove``.
    Each child resolves its own template. Class and background lines accept ``lines[*].item_ref`` in
    place of ``item_id``. A level grant accepts top-level ``item_ref`` in place
    of ``coin_bag_item_id``. Both refer to an earlier item in the bundle.

    Each ``enchantment_retires`` and ``enchantment_updates`` entry changes an
    existing enchantment by ``enchantment_id`` (optional ``temp_id``, default
    ``$enchantment_retire1`` or ``$enchantment_update1``). Each ``enchantments`` and
    ``enchanted_items`` entry needs a ``temp_id``. An enchanted item takes
    ``base_item_id`` or ``base_item_ref`` and ``enchantment_id`` or
    ``enchantment_ref`` (a ref points to an earlier child). Stock entries may use
    ``enchantment_lines`` and ``lines[*].base_item_ref`` with ``enchantment_ref``.

    Children are created in order: new tags, character options, subclasses,
    feats, features and spells first (one bundle holds up to 25 whole
    subclasses, each with its features and their options), then item retires,
    then item updates, then items, then enchantment retires, updates, enchantments
    and enchanted items, then
    shops, then stock, then the rotation, then the action, then the
    quest and starting entries. Validation lets a later update or new item
    reuse a name that an earlier retire or rename freed. For example, retiring
    "Rope" and renaming "Hempen rope (50 ft)" to "Rope" in one bundle validates
    and approves in one step. Only one update or retire child may target the
    same item name. Approving one child alone is refused while a child it
    depends on is still pending, and the refusal names that child.

    An action's reward items and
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
    value_cp is the price of value_units units, not of one unit (value_units
    defaults to 1). Example: arrows sell 20 for 1 gp, so value_cp=100,
    value_units=20, unit_name=arrow. Weight works the same way: weight_lb is
    the weight of weight_units units. This applies to each item in the bundle.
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
    if item_retires is not None:
        flat["item_retires"] = item_retires
    if item_updates is not None:
        flat["item_updates"] = item_updates
    if items is not None:
        flat["items"] = items
    for key, value in (
        ("enchantment_retires", enchantment_retires),
        ("enchantment_updates", enchantment_updates),
        ("enchantments", enchantments),
        ("enchanted_items", enchanted_items),
    ):
        if value is not None:
            flat[key] = value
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

    if new_tags is not None:
        flat["new_tags"] = new_tags
    if character_options is not None:
        flat["character_options"] = character_options
    for key, value in (
        ("subclasses", subclasses),
        ("feats", feats),
        ("features", features),
        ("spells", spells),
    ):
        if value is not None:
            flat[key] = value
    if goals is not None:
        flat["goals"] = goals
    if starting_entries is not None:
        flat["starting_entries"] = starting_entries

    try:
        children_raw = flat_to_children(flat)
    except ChangeInvalid as exc:
        raise ToolError(str(exc)) from exc

    if not children_raw:
        raise ToolError(
            "A bundle needs 1 or more children: provide new_tags, character_options, "
            "subclasses, feats, features, spells, item_retires, item_updates, items, "
            "enchantment_retires, enchantment_updates, enchantments, "
            "enchanted_items, shops, stock, a rotation, an action, a quest, goals or "
            "starting_entries."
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
        raise change_invalid_to_tool_error(exc) from exc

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
        matches = find_similar_item_names(club, child_name, exclude_change_ids=exclude_ids)
        if matches:
            warnings.append(f"{temp_id}: {format_similar_warning(matches)}")
            similar_items.append({"temp_id": temp_id, "name": child_name, "matches": matches})

    # Where-used warnings for item_retire children and renames (never blocks)
    from accounts.permissions import can_see_gm_details
    from items.where_used import usage_warnings

    can_see_gm = can_see_gm_details(connection.user, club)
    for child_raw in children_raw:
        kind = child_raw.get("kind")
        if kind not in ("item_retire", "item_update"):
            continue
        payload = child_raw.get("payload", {})
        if kind == "item_update" and not payload.get("new_name"):
            continue
        temp_id = child_raw.get("temp_id", "")
        for warn in usage_warnings(club, kind, payload, can_see_gm=can_see_gm):
            warnings.append(f"{temp_id}: {warn}")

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
        "review_url": absolute_url(mcp_ctx, "agent_access:bundle_detail", change.club, change.pk),
        "children": _serialize_children(change),
        "warnings": warnings or [],
        "similar_items": similar_items or [],
    }
