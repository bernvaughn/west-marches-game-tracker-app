"""Agent tools: propose class, species, subclass and background features (A79).

An option choice needs at least one option.
"""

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
def propose_option_feature(
    ctx,
    mcp_ctx: Context,
    source_type: str = "",
    source_id: int | None = None,
    name: str = "",
    level: int = 1,
    description: str = "",
    sort_order: int | None = None,
    is_active: bool = True,
    grants_skills: list[str] | None = None,
    grants_saves: list[str] | None = None,
    choice_kind: str = "",
    choice_count: int = 0,
    choice_from: list[str] | None = None,
    options: list[dict[str, str]] | None = None,
    class_role: str = "any",
    note: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Propose a new feature of a species, class, subclass or background.

    Never deletes. Nothing changes until a club admin approves it. Only a club
    admin's connection may propose; others are refused. Every problem is
    reported at once.

    `source_type` is species, classes, subclasses or backgrounds. `source_id`
    is the id of that source (list_character_options, list_subclasses). The
    name has at most 80 characters. `level` is 1 to 20. The description has at
    most 4000 characters. `grants_skills` and `grants_saves` list skill keys and save (ability) keys
    the feature gives. `choice_kind` is blank (no choice), skill, expertise,
    feat, option or subclass. `choice_count` is how many picks (0 to 10).
    `choice_from` holds skill keys for skill and expertise, feat categories
    for feat, and is empty for option and subclass; empty means any.
    `options` is a list of {name, description} for choice_kind option.
    `class_role` is any, first (first class only) or added (added by
    multiclassing). It is only allowed on a class feature.
    character_options.rules.validate_feature is the shared check.

    Limits: name 80 chars, description 4000 chars, option description 1000
    chars, note 2000 chars, idempotency_key 200 chars.
    """
    return _submit(
        ctx,
        mcp_ctx,
        "option_feature_create",
        "feature",
        {
            "source_type": source_type,
            "source_id": source_id,
            "name": name,
            "level": level,
            "description": description,
            "sort_order": sort_order,
            "is_active": is_active,
            "grants_skills": grants_skills,
            "grants_saves": grants_saves,
            "choice_kind": choice_kind,
            "choice_count": choice_count,
            "choice_from": choice_from,
            "options": options,
            "class_role": class_role,
        },
        note,
        idempotency_key,
    )


@agent_tool()
def propose_option_feature_update(
    ctx,
    mcp_ctx: Context,
    feature_id: int | None = None,
    name: str | None = None,
    level: int | None = None,
    description: str | None = None,
    sort_order: int | None = None,
    is_active: bool | None = None,
    grants_skills: list[str] | None = None,
    grants_saves: list[str] | None = None,
    choice_kind: str | None = None,
    choice_count: int | None = None,
    choice_from: list[str] | None = None,
    options: list[dict[str, str]] | None = None,
    class_role: str | None = None,
    note: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Propose a change to a feature.

    Never deletes. Nothing changes until a club admin approves it. Only a club
    admin's connection may propose; others are refused. Every problem is
    reported at once.

    Name the feature by `feature_id` (from list_option_features). It cannot
    move to another source. Send only what changes. `options` replaces the whole
    list: options match by name, ignoring case, and an option left out is
    deactivated, never deleted. Send `is_active` false to deactivate the
    feature. `grants_skills` and `grants_saves` list skill keys and save (ability) keys
    the feature gives. `choice_kind` is blank (no choice), skill, expertise,
    feat, option or subclass. `choice_count` is how many picks (0 to 10).
    `choice_from` holds skill keys for skill and expertise, feat categories
    for feat, and is empty for option and subclass; empty means any.
    `options` is a list of {name, description} for choice_kind option.
    `class_role` is any, first (first class only) or added (added by
    multiclassing). It is only allowed on a class feature.
    character_options.rules.validate_feature is the shared check.

    Limits: name 80 chars, description 4000 chars, option description 1000
    chars, note 2000 chars, idempotency_key 200 chars.
    """
    return _submit(
        ctx,
        mcp_ctx,
        "option_feature_update",
        "feature",
        {
            "feature_id": feature_id,
            "name": name,
            "level": level,
            "description": description,
            "sort_order": sort_order,
            "is_active": is_active,
            "grants_skills": grants_skills,
            "grants_saves": grants_saves,
            "choice_kind": choice_kind,
            "choice_count": choice_count,
            "choice_from": choice_from,
            "options": options,
            "class_role": class_role,
        },
        note,
        idempotency_key,
    )
