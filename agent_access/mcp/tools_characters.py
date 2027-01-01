"""Agent tool: get a single character's sheet, balance, items and history."""

from typing import Any

from django.db.models import Prefetch

from accounts.permissions import can_view_inventory
from character_build import build
from character_build.training import Training
from items.models import Item
from ledger.coins import format_coins
from ledger.models import LedgerEntry, LedgerLine
from ledger.services import coin_balance, item_quantities
from player_characters.classes import class_rows, class_summary_with_subclass, prefetch_classes
from player_characters.models import PERSONALITY_FIELDS, Character

from .paging import paginate
from .server import ToolError, agent_tool
from .tools_character_build import build_block


def character_status(character: Character) -> str:
    """Return the character's life status: 'archived', 'dead', or 'living'.

    Archived takes precedence over dead.
    """
    if character.is_archived:
        return "archived"
    if character.is_dead:
        return "dead"
    return "living"


@agent_tool(read_only=True)
def get_character(
    ctx,
    character_id: int,
    limit: int = 20,
    offset: int = 0,
) -> dict[str, Any]:
    """Get a character's sheet, armor and weapon training, items, coin balance and history.

    `character_id` must belong to this club. Unknown or other-club id gives the
    same "No character" error.

    Returns:
    - `id`, `name`, `owner_display_name`, `status` ("archived", "dead", "living"),
      `died_on` (ISO date or null), `level`, `char_class`, `species`, `background`.
      `level` is the total level (the sum of all class levels). `char_class` is the
      name of the first class only.
    - `physical_description` = what the character looks like, as plain text.
    - `height_in` (whole inches) and `weight_lb` (whole pounds) = the character's height
      and weight, or null when not set.
    - `personality_traits`, `ideals`, `bonds`, `flaws` = plain text. Only for the owner, a GM
      or a club admin; other connections do not get these keys.
    - `classes` = every class, first class first: `{class_id, class_name, level,
      is_first}`. `class_id` is null for a custom first class. `level` is null when
      the total level is blank. `class_summary` is the first class name for a single
      class, "Fighter 3 / Wizard 2" for several, and "" when there is no class. A picked
      subclass shows in brackets after its class, for example "Barbarian (Path of the
      World Tree)". `char_class` and `classes[].class_name` stay the plain class name.
    - `coins` (int copper), `coins_formatted` (formatted via format_coins).
    - `items` = list of `{item_id, item_name, quantity}` for items with quantity > 0,
      sorted by item name then id. Armor, shields and weapons add `trained` (true, false
      or null if unknown). Weapon training can be known even when the club lacks armor
      data and `training_known` is false.
    - `history` = paged history entries, newest first. Each entry has:
      `entry_id`, `date` (ISO), `kind`, `note` (blank if entry has a source_message),
      `via_agent` (bool), `reverses_entry_id` (int or null),
      `lines` = list of `{item_id, item_name, quantity, coins, coins_formatted}`.
    - `history_total`, `has_more`, `offset`, `limit` for paging.
    - `build` = `{total_level, level_is_blank, proficiency_bonus, class_levels, saves,
      skills, tools, resistances, armor_training, weapon_training, training_known,
      features, pending_choices, sheet_numbers, ac_method, worn,
      pending_parts, abilities, hit_points, spellcasting}`, from the character build core.
      `resistances` lists damage resistances. `armor_training` includes shields and
      `weapon_training` lists weapon grants. All three list `{key, label, sources}`.
      `training_known` is false if the sheet lacks starting class weapon training or
      club armor data. In that case, empty lists can mean unknown training.
      `sheet_numbers` holds
      each worked number (total, advantage, base (label, amount, detail), lines,
      adjustment). `ac_method` is "hand" or "worked". `abilities` has `method`
      (roll, array, point_buy, free or blank), `method_label`, `base` (six ability keys
      to int or null, before any bonus) and `latest_roll` (`formula`, `formula_words`,
      `totals`, `at`) or null. `hit_points` has `rule` (fixed, roll or both),
      `hand_number`, `max_hp_entered`, `levels` (class, class level, die, method,
      value, pending) and `pending_levels`. No tool chooses or rolls hit points.
      `spellcasting` has `sources` (key, label, ability, caster_type, spell_attack, save_dc,
      cantrips_known, spells_prepared, max_spell_level, cantrips_picked, spells_picked and
      `picks`) and `slots` (levels, caster_level, working, pact). Each source also
      has `list_class_id` and `granted` (spell_id, name, spell_level, always_prepared
      and `from`, the subclass name). No tool picks spells.
      `worn` lists the worn marks: item_id, item_name, role (armor, shield, bonus) and
      `counts` (true when the character holds the item). No tool sets marks or the method.
      `advantage` is true when a counted line gives advantage on
      the roll; only initiative has it. Each line has label, amount, detail, counted and
      advantage. An advantage line has amount null.
      Each pick and each granted feature carries `parts`.

    Never returns: owner email, character `description` (the player's "Additional details"
    box), `created_by`, `source_message`.
    A history entry's `note` is blanked on entries that have a `source_message` (it may refer
    to a private message).
    """
    # Club-scoped lookup; missing or other-club id gives the same error
    character = (
        prefetch_classes(Character.objects.for_club(ctx.club)).filter(pk=character_id).first()
    )
    if not character:
        raise ToolError(f"No character with id {character_id} in this club.")

    # Coin balance and formatted
    coins = coin_balance(character)
    coins_formatted = format_coins(coins)

    # Item quantities (non-zero only)
    quantities = item_quantities(character)
    training = Training(character, build.load_build(character))
    item_ids = [pk for pk, qty in quantities.items() if qty > 0]
    held = Item.objects.filter(pk__in=item_ids).select_related("base_item")
    trained = training.for_items(held)
    items = []
    for item in sorted(held, key=lambda item: (item.name, item.pk)):
        row = {"item_id": item.pk, "item_name": item.name, "quantity": quantities[item.pk]}
        if item.pk in trained:
            row["trained"] = trained[item.pk]
        items.append(row)

    # Ledger history with paging (newest first)
    # Prefetch lines with items to avoid N+1
    history_qs = (
        LedgerEntry.objects.filter(character=character)
        .prefetch_related(
            Prefetch(
                "lines",
                queryset=LedgerLine.objects.select_related("item").order_by("id"),
                to_attr="prefetched_lines",
            )
        )
        .order_by("-date", "-id")
    )

    history_rows, history_meta = paginate(history_qs, limit, offset)

    history = []
    for entry in history_rows:
        # Blank note if entry has a source_message (may refer to private message)
        note = "" if entry.source_message_id else (entry.note or "")
        lines = []
        for line in entry.prefetched_lines:
            line_data = {
                "item_id": line.item_id,
                "item_name": line.item.name if line.item else None,
                "quantity": line.quantity,
                "coins": line.coins,
                "coins_formatted": format_coins(line.coins),
            }
            lines.append(line_data)
        history.append(
            {
                "entry_id": entry.pk,
                "date": entry.date.isoformat(),
                "kind": entry.kind,
                "note": note,
                "via_agent": entry.via_agent,
                "reverses_entry_id": entry.reverses_id,
                "lines": lines,
            }
        )

    result = {
        "id": character.pk,
        "name": character.name,
        "physical_description": character.physical_description,
        "height_in": character.height_in,
        "weight_lb": character.weight_lb,
        "owner_display_name": character.owner.user.display_name,
        "status": character_status(character),
        "died_on": character.died_on.isoformat() if character.died_on else None,
        "level": character.level,
        "char_class": character.char_class,
        "classes": [
            {
                "class_id": r.character_class.pk if r.character_class else None,
                "class_name": r.name,
                "level": r.level,
                "is_first": r.is_first,
            }
            for r in class_rows(character)
        ],
        "class_summary": class_summary_with_subclass(character),
        "species": character.species,
        "background": character.background,
        "coins": coins,
        "coins_formatted": coins_formatted,
        "items": items,
        "history": history,
        "history_total": history_meta["total"],
        "has_more": history_meta["has_more"],
        "offset": history_meta["offset"],
        "limit": history_meta["limit"],
        "build": build_block(character, training=training),
    }
    if can_view_inventory(ctx.user, character):
        result.update({name: getattr(character, name) for name in PERSONALITY_FIELDS})
    return result
