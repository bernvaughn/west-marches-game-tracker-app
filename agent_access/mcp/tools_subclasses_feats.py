"""Agent tools: propose subclasses and feats (A78)."""

from functools import partial
from typing import Any

from mcp.server.mcpserver import Context

from agent_access.mcp._common import check_text_args, serialize_change, submit_proposal
from agent_access.mcp.server import agent_tool

_serialize_change = partial(serialize_change, before_applied=True, note_created=True)


def _submit(ctx, mcp_ctx, kind, noun, values, note, idempotency_key):
    check_text_args(note=note, idempotency_key=idempotency_key, name_required=False)
    raw = {k: v for k, v in values.items() if v is not None}
    return submit_proposal(
        ctx, mcp_ctx, kind, noun, raw, note, idempotency_key, _serialize_change, dedupe=None
    )


@agent_tool()
def propose_subclass(
    ctx,
    mcp_ctx: Context,
    class_id: int | None = None,
    name: str = "",
    description: str = "",
    sort_order: int | None = None,
    edition: str | None = None,
    spell_list_class_id: int | None = None,
    features: list[dict] | None = None,
    note: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Propose a new subclass of a class, with its features.

    Never deletes. Nothing changes until a club admin approves it. Only a club
    admin's connection may propose; others are refused. Every problem is
    reported at once.

    `class_id` comes from list_character_options (option_type classes). The name
    has at most 60 characters and is unique per class, ignoring case. The
    description has at most 4000 characters. `sort_order` is optional.
    Set `spell_list_class_id` to another class's id to use its spell list.

    `edition` is 2014, 2024 or both. Left out, the subclass is for both. The
    class must cover it. A name is unique per class within an edition, and a
    both row clashes with every edition. `features` holds at most 30 features
    with the keys of propose_option_feature, except source_type and source_id.
    Each feature may hold `options` (for choice_kind option) or `spells`.
    Each spell grant has spell_id, level and always_prepared. Level defaults
    to the feature level and always_prepared defaults to true. A feature without
    `edition` takes the subclass's edition. The whole subclass, with all its
    features and options, is one pending proposal and applies or fails as one.
    For several subclasses use propose_bundle `subclasses`. Undo is refused once a character picked
    it or one of its features.

    Limits: name 60 chars, description 4000 chars, note 2000 chars,
    idempotency_key 200 chars.
    """
    return _submit(
        ctx,
        mcp_ctx,
        "subclass_create",
        "subclass",
        {
            "class_id": class_id,
            "name": name,
            "description": description,
            "sort_order": sort_order,
            "edition": edition,
            "spell_list_class_id": spell_list_class_id,
            "features": features,
        },
        note,
        idempotency_key,
    )


@agent_tool()
def propose_subclass_update(
    ctx,
    mcp_ctx: Context,
    subclass_id: int | None = None,
    name: str | None = None,
    description: str | None = None,
    sort_order: int | None = None,
    is_active: bool | None = None,
    edition: str | None = None,
    spell_list_class_id: int | None = None,
    note: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Propose a change to a subclass: rename, set its edition, describe, reorder or deactivate.

    Never deletes. Nothing changes until a club admin approves it. Only a club
    admin's connection may propose; others are refused. Every problem is
    reported at once.

    Name the subclass by `subclass_id` (from list_subclasses). Send only what
    changes. The class cannot change. `edition` is 2014, 2024 or both. Left out,
    the edition stays. The class and every feature must cover it. `is_active`
    false deactivates, true reactivates. Undo restores the earlier state.
    Set `spell_list_class_id` to another class's id to use its list, or 0 to
    use the parent class's own list. Omit it to keep the current list.

    Limits: name 60 chars, description 4000 chars, note 2000 chars,
    idempotency_key 200 chars.
    """
    return _submit(
        ctx,
        mcp_ctx,
        "subclass_update",
        "subclass",
        {
            "subclass_id": subclass_id,
            "name": name,
            "description": description,
            "sort_order": sort_order,
            "is_active": is_active,
            "edition": edition,
            "spell_list_class_id": spell_list_class_id,
        },
        note,
        idempotency_key,
    )


@agent_tool()
def propose_feat(
    ctx,
    mcp_ctx: Context,
    name: str = "",
    category: str = "general",
    prerequisite: str = "",
    repeatable: bool = False,
    description: str = "",
    sort_order: int | None = None,
    effects: list[dict[str, Any]] | None = None,
    edition: str | None = None,
    note: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Propose a new feat.

        Never deletes. Nothing changes until a club admin approves it. Only a club
        admin's connection may propose; others are refused. Every problem is
        reported at once.

        `category` is origin, general, fighting_style, epic_boon or other.
        `prerequisite` is free text, at most 200 characters. `repeatable` says
        whether a character may take the feat more than once. The name has at most
        60 characters and is unique per club within an edition, ignoring case.
    `sort_order` is optional. `edition` is 2014, 2024 or both. Left out, the feat
    is for both editions. A "both" feat clashes with every edition.
    `effects` lists what the feat does to sheet numbers; see effects_rule in
    describe_mcp topic character_build.

        Limits: name 60 chars, description 4000 chars, note 2000 chars,
        idempotency_key 200 chars.
    """
    return _submit(
        ctx,
        mcp_ctx,
        "feat_create",
        "feat",
        {
            "name": name,
            "category": category,
            "prerequisite": prerequisite,
            "repeatable": repeatable,
            "description": description,
            "sort_order": sort_order,
            "effects": effects,
            "edition": edition,
        },
        note,
        idempotency_key,
    )


@agent_tool()
def propose_feat_update(
    ctx,
    mcp_ctx: Context,
    feat_id: int | None = None,
    name: str | None = None,
    category: str | None = None,
    prerequisite: str | None = None,
    repeatable: bool | None = None,
    description: str | None = None,
    sort_order: int | None = None,
    is_active: bool | None = None,
    effects: list[dict[str, Any]] | None = None,
    edition: str | None = None,
    note: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Propose a change to a feat.

    Never deletes. Nothing changes until a club admin approves it. Only a club
    admin's connection may propose; others are refused. Every problem is
    reported at once.

    Name the feat by `feat_id` (from list_feats). Send only what changes.
    `is_active` false deactivates, true reactivates. Undo restores the earlier
    state. `edition` is 2014, 2024 or both. Left out, the edition stays. The name
    is unique within an edition; a "both" feat clashes with every edition.
    `effects` lists what the feat does to sheet numbers; see effects_rule in
    describe_mcp topic character_build. Left out, the effects stay.

    Limits: name 60 chars, description 4000 chars, note 2000 chars,
    idempotency_key 200 chars.
    """
    return _submit(
        ctx,
        mcp_ctx,
        "feat_update",
        "feat",
        {
            "feat_id": feat_id,
            "name": name,
            "category": category,
            "prerequisite": prerequisite,
            "repeatable": repeatable,
            "description": description,
            "sort_order": sort_order,
            "is_active": is_active,
            "effects": effects,
            "edition": edition,
        },
        note,
        idempotency_key,
    )
