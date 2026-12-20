"""Agent tool: read a character's play copy (the boxes of a sheet and what is spent)."""

from typing import Any

from accounts.permissions import can_view_inventory
from play_tracker import state as play_state
from play_tracker.models import PlayCopy
from play_tracker.tracker import Tracker
from player_characters import life
from player_characters.models import Character

from .server import ToolError, agent_tool

NO_COPY = "No play copy for that character in this club."
OTHER_COPIES_MAX = 10


@agent_tool(read_only=True)
def get_play_copy(ctx, character_id: int, play_copy_id: int | None = None) -> dict[str, Any]:
    """Get a character's play copy: its boxes, what is spent and left, notes and conditions.

    Without `play_copy_id` you get the newest live copy. Only the owner, a GM or a club
    admin can read it. Every other case gives the same "No play copy" error.

    Returns:
    - `id`, `name` (may be blank), `display_name`, `character_id`, `character_name`,
      `started_at`, `updated_at` (ISO times; any save changes it), `read_only` (true when
      the character is dead or archived).
    - `snapshot` = the sheet locked in at start: `version`, `edition`, `header`, `max_hp`,
      `reference`, `boxes`, `spells` (per spell: `name`, `level`, `source`, `concentration`,
      `ritual`, `own`; absent on a copy started before spell lists).
    - `state` = `hp`, `temp_hp`, `death` (`success`, `fail`) and `spent` (box key to count).
    - `boxes` = per box, in sheet order: `key`, `kind` (hit_dice, spell_slot, pact_slot,
      feature_use, item_use), `label`, `count`, `spent`, `left`, `recharge` (short, long,
      short_or_long, short_one, dawn, hit_dice or blank), `group`.
    - `notes` (text), `conditions` (list of text).
    - `other_copies` = up to 10 other live copies of the character, newest first:
      `id`, `display_name`, `started_at`.

    No tool spends, restores, rests or writes notes; the player does that on the play
    copy page.
    """
    character = Character.objects.for_club(ctx.club).filter(pk=character_id).first()
    if character is None or not can_view_inventory(ctx.user, character):
        raise ToolError(NO_COPY)
    copies = PlayCopy.objects.for_club(ctx.club).live().filter(character=character)
    if play_copy_id is not None:
        copy = copies.filter(pk=play_copy_id).first()
    else:
        copy = copies.order_by("-started_at", "-id").first()
    if copy is None:
        raise ToolError(NO_COPY)

    state = play_state.clean(copy.state, copy.snapshot)
    boxes = [
        {
            "key": box.key,
            "kind": box.kind,
            "label": box.label,
            "count": box.count,
            "spent": state["spent"].get(box.key, 0),
            "left": play_state.left(state, box),
            "recharge": box.recharge,
            "group": box.group,
        }
        for box in Tracker.from_snapshot(copy.snapshot).boxes
    ]
    others = copies.exclude(pk=copy.pk).order_by("-started_at", "-id")[:OTHER_COPIES_MAX]
    return {
        "id": copy.pk,
        "name": copy.name,
        "display_name": copy.display_name,
        "character_id": character.pk,
        "character_name": character.name,
        "started_at": copy.started_at.isoformat(),
        "updated_at": copy.updated_at.isoformat(),
        "read_only": not life.can_act(character),
        "snapshot": copy.snapshot,
        "state": state,
        "boxes": boxes,
        "notes": copy.notes,
        "conditions": list(copy.conditions or []),
        "other_copies": [
            {"id": o.pk, "display_name": o.display_name, "started_at": o.started_at.isoformat()}
            for o in others
        ],
    }
