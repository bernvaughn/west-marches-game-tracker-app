"""Propose location and encounter changes for site review."""

from typing import Any

from mcp.server.mcpserver import Context

from accounts.permissions import is_club_admin, is_game_master

from ._common import check_text_args, serialize_change, submit_proposal
from .server import ToolError, agent_tool


def _submit(ctx, mcp_ctx, kind, raw, note, idempotency_key):
    if not (is_game_master(ctx.user, ctx.club) or is_club_admin(ctx.user, ctx.club)):
        raise ToolError("Only a GM's or club admin's connection can propose this change.")
    check_text_args(
        name=raw.get("name"),
        name_required=kind == "location_create",
        note=note,
        idempotency_key=idempotency_key,
    )
    return submit_proposal(
        ctx, mcp_ctx, kind, kind.replace("_", " "), raw, note, idempotency_key, serialize_change
    )


@agent_tool(feature="map", strict_args=True)
def propose_location(
    ctx,
    mcp_ctx: Context,
    map_id: int,
    q: int,
    r: int,
    name: str,
    target_band: str = "",
    player_notes: str = "",
    gm_notes: str = "",
    note: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Propose a location on tile (q, r). A GM or club admin approves it on the site.

    Use list_maps for map_id. Choose target_band from describe_mcp allowed_values.bands
    or leave it empty. Give a name up to 200 characters and up to 5000 characters per note field.
    """
    raw = {
        "map_id": map_id,
        "q": q,
        "r": r,
        "name": name,
        "target_band": target_band,
        "player_notes": player_notes,
        "gm_notes": gm_notes,
    }
    return _submit(ctx, mcp_ctx, "location_create", raw, note, idempotency_key)


@agent_tool(feature="map", strict_args=True)
def propose_location_update(
    ctx,
    mcp_ctx: Context,
    location_id: int,
    name: str | None = None,
    target_band: str | None = None,
    player_notes: str | None = None,
    gm_notes: str | None = None,
    note: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Propose edits to a location. A GM or club admin approves them on the site.

    Use list_map_locations for location_id. Give at least one field. An empty string
    clears a band or notes. See describe_mcp allowed_values.bands for band keys.
    """
    fields = {
        "name": name,
        "target_band": target_band,
        "player_notes": player_notes,
        "gm_notes": gm_notes,
    }
    raw = {"location_id": location_id, **{k: v for k, v in fields.items() if v is not None}}
    return _submit(ctx, mcp_ctx, "location_update", raw, note, idempotency_key)


@agent_tool(feature="map", strict_args=True)
def propose_encounter(
    ctx,
    mcp_ctx: Context,
    location_id: int,
    text: str,
    date: str | None = None,
    note: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Propose an encounter at a location. A GM or club admin approves it on the site.

    Use list_map_locations for location_id. Give up to 5000 characters of text.
    Omit date for an undated encounter or use YYYY-MM-DD.
    """
    raw = {"location_id": location_id, "text": text, "date": date}
    return _submit(ctx, mcp_ctx, "encounter_create", raw, note, idempotency_key)


@agent_tool(feature="map", strict_args=True)
def propose_visits(
    ctx,
    mcp_ctx: Context,
    map_id: int,
    q: int,
    r: int,
    character_ids: list[int],
    date: str = "",
    note: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Propose visits to tile (q, r). Skip characters already recorded there.

    Give 1 to 100 distinct character IDs. Use YYYY-MM-DD or leave date empty for
    today in the club's time zone. A GM or club admin approves visits on the site.
    """
    raw = {"map_id": map_id, "q": q, "r": r, "character_ids": character_ids, "date": date}
    return _submit(ctx, mcp_ctx, "tile_visits", raw, note, idempotency_key)
