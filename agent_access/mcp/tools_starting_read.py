"""Agent tools: read a club's starting equipment tables (A42)."""

from typing import Any

from django.db.models import Prefetch

from agent_access.change_kinds.base import ChangeInvalid
from agent_access.change_kinds.starting_common import group_level_bands, resolve_template
from agent_access.mcp.server import ToolError, agent_tool
from character_options.models import Background, CharacterClass
from starting_equipment.magic import MAGIC
from starting_equipment.models import (
    MagicEntitlement,
    StartingEquipmentBackgroundEntry,
    StartingEquipmentBackgroundLine,
    StartingEquipmentClassEntry,
    StartingEquipmentClassLine,
    StartingEquipmentLevelCoins,
    StartingEquipmentTemplate,
)


def _line_dicts(lines) -> list[dict[str, Any]]:
    """Serialize entry lines with item, quantity, choice group, option and line coins."""
    return [
        {
            "item_id": line.item_id,
            "item_name": line.item.name,
            "quantity": line.quantity,
            "choice_group": line.choice_group,
            "choice_option": line.choice_option,
            "coins_cp": line.coins_cp,
        }
        for line in lines
    ]


def _magic_entitlements(template) -> list[dict[str, Any]]:
    """Group stored MagicEntitlement rows into bands with rarity counts.

    One output per stored (min_level, max_level) band, ordered by level.
    Rarity keys are rarity values (e.g. "common") in MAGIC order.
    """
    rarity_order = {rarity.value: i for i, rarity in enumerate(MAGIC)}
    rows = MagicEntitlement.objects.filter(template=template).order_by("min_level", "max_level")
    bands: dict[tuple[int, int], dict[str, int]] = {}
    for row in rows:
        bands.setdefault((row.min_level, row.max_level), {})[row.rarity] = row.count
    out = []
    for min_level, max_level in sorted(bands):
        rarities = bands[(min_level, max_level)]
        ordered = dict(
            sorted(rarities.items(), key=lambda kv: rarity_order.get(kv[0], len(rarity_order)))
        )
        out.append({"min_level": min_level, "max_level": max_level, "rarities": ordered})
    return out


@agent_tool(read_only=True)
def list_starting_equipment(ctx, template: str = "") -> dict[str, Any]:
    """Read this club's starting equipment tables for one template (A42).

    Read only: nothing changes. Only this club's data is returned.

    `template` is optional and names a starting equipment template,
    matched case-insensitively. Blank or omitted uses the club's active
    template. An unknown name is refused with the club's template names.

    The response has:
    - `template`: the selected template's `template_id`, `name`, `is_active`,
      `description`.
    - `templates`: all of the club's template names, in name order.
    - `class_entries`: each with `entry_id`, `class`, `min_level`,
      `max_level`, `coins_cp`, `gold_option_cp`, and `lines`. Use `entry_id` to match an entry
      in a proposal, so the level range can change.
    - `background_entries`: each with `entry_id`, `background`, `coins_cp`,
      `gold_option_cp`, and `lines`. `gold_option_cp` is the copper offered
      instead of the kit (Option B); null means only the kit.
    - `level_grants`: level bands (`min_level`, `max_level`, `coins_cp`,
      `coin_bag_id`, `coin_bag_name`; the bag fields are null without a bag).
    - `magic_entitlements`: each stored band (`min_level`, `max_level`,
      `rarities` mapping rarity value to count).
    - `active_classes`, `active_backgrounds`: the club's active option names
      in name order.

    Both entry tables list `lines` as `item_id`, `item_name`, `quantity`, and
    `choice_group` (blank for a fixed line), `choice_option` (the kit a choice line
    belongs to, blank when it is its own option) and `coins_cp` (coins the line
    adds when granted), ordered by choice group and id.

    Coin amounts are in copper: 10 cp = 1 sp, 10 sp = 1 gp, 10 gp = 1 pp, so 5 sp is 50.
    """
    club = ctx.club
    try:
        resolved = resolve_template(club, template)
    except ChangeInvalid as exc:
        raise ToolError(str(exc)) from exc
    tpl = resolved["template"]

    template_names = list(
        StartingEquipmentTemplate.objects.for_club(club)
        .order_by("name")
        .values_list("name", flat=True)
    )

    class_lines = StartingEquipmentClassLine.objects.select_related("item").order_by(
        "choice_group", "id"
    )
    class_entries = (
        StartingEquipmentClassEntry.objects.filter(template=tpl)
        .select_related("class_option")
        .prefetch_related(Prefetch("lines", queryset=class_lines))
    )

    background_lines = StartingEquipmentBackgroundLine.objects.select_related("item").order_by(
        "choice_group", "id"
    )
    background_entries = (
        StartingEquipmentBackgroundEntry.objects.filter(template=tpl)
        .select_related("background_option")
        .prefetch_related(Prefetch("lines", queryset=background_lines))
    )

    level_rows = list(
        StartingEquipmentLevelCoins.objects.filter(template=tpl).select_related("coin_bag")
    )
    bag_names = {row.coin_bag_id: row.coin_bag.name for row in level_rows if row.coin_bag_id}
    level_grants = [
        {
            "min_level": band.min_level,
            "max_level": band.max_level,
            "coins_cp": band.coins_cp,
            "coin_bag_id": band.coin_bag_id,
            "coin_bag_name": bag_names.get(band.coin_bag_id),
        }
        for band in group_level_bands(level_rows)
    ]

    active_classes = list(
        CharacterClass.objects.for_club(club)
        .filter(is_active=True)
        .order_by("name")
        .values_list("name", flat=True)
    )
    active_backgrounds = list(
        Background.objects.for_club(club)
        .filter(is_active=True)
        .order_by("name")
        .values_list("name", flat=True)
    )

    return {
        "template": {
            "template_id": tpl.pk,
            "name": tpl.name,
            "is_active": tpl.is_active,
            "description": tpl.description,
        },
        "templates": template_names,
        "class_entries": [
            {
                "entry_id": entry.pk,
                "class": entry.class_option.name,
                "min_level": entry.min_level,
                "max_level": entry.max_level,
                "coins_cp": entry.coins_cp,
                "gold_option_cp": entry.gold_option_cp,
                "lines": _line_dicts(entry.lines.all()),
            }
            for entry in class_entries
        ],
        "background_entries": [
            {
                "entry_id": entry.pk,
                "background": entry.background_option.name,
                "coins_cp": entry.coins_cp,
                "gold_option_cp": entry.gold_option_cp,
                "lines": _line_dicts(entry.lines.all()),
            }
            for entry in background_entries
        ],
        "level_grants": level_grants,
        "magic_entitlements": _magic_entitlements(tpl),
        "active_classes": active_classes,
        "active_backgrounds": active_backgrounds,
    }
