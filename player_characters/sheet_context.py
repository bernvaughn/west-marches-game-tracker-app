"""Context for the character sheet: one shared part and one function for each tab.

``shared_context`` builds the header, toolbar, notices and permissions. Each tab
function takes the request, the character and the shared context. It returns only
the keys that its ``_tab_<name>.html`` partial reads.
"""

from django.db.models import Prefetch, prefetch_related_objects
from django.urls import reverse

from accounts.features import feature_enabled
from accounts.permissions import can_view_inventory
from character_ac import unworn
from character_build import adjustments
from character_build.attacks import attack_rows
from character_build.build import load_build
from character_options.custom_values import review_states
from items.models import ClubWeightSettings, ContainerSlot
from ledger.models import LedgerEntry, LedgerLine
from quests.services import needed_by_open_quests
from starting_equipment.magic import MAGIC, magic_claim_done, magic_step_open
from starting_equipment.models import MagicItemRequest, MagicStartingSlot
from starting_equipment.services import explain_starting_equipment, needs_choices

from . import inventory_groups, life
from .access import owns_character
from .carrying import (
    calculate_carried_weight,
    carrying_capacity,
    format_carrying_line,
    over_capacity,
)
from .favorites import favorite_item_ids
from .junk import get_junk_summary
from .life import can_act, inventory_lock_reason, inventory_lock_url, sell_block_reason
from .notes import item_notes
from .player_shop import for_sale_count, listed_rows, stall_block_reason
from .selection import selected_character
from .sheet import (
    ability_groups,
    ability_rows,
    coin_summary,
    combat_numbers,
    initiative_label,
    inventory_rows,
    inventory_values,
    passive_perception_label,
    xp_progress,
)


def shared_context(request, club, character, *, can_view, is_admin, is_gm, template):
    """Return the keys of the header, toolbar, notices and permissions."""
    is_owner = owns_character(request.user, character)
    selected = selected_character(request)
    can_claim_starting_equipment = bool(
        (is_owner or is_admin or is_gm)
        and not character.starting_equipment_claimed
        and template is not None
        and (character.char_class or character.background)
    )
    starting_choices_url = None
    if can_claim_starting_equipment and needs_choices(character, template):
        starting_choices_url = reverse(
            "starting_equipment:choices",
            kwargs={"club_slug": club.slug, "character_pk": character.pk},
        )
    lock_reason = ""
    lock_url = ""
    can_mark_starting_items = False
    starting_items_marked = False
    if can_view:
        if life.can_act(character):
            lock_reason = inventory_lock_reason(character)
            if lock_reason:
                # Prefer the starting choices; else the magic step; else the sheet notice.
                if starting_choices_url:
                    lock_url = starting_choices_url
                else:
                    step_url = inventory_lock_url(character)
                    if step_url:
                        lock_url = step_url
                    else:
                        lock_url = (
                            reverse("characters:detail", args=[club.slug, character.pk])
                            + "#sheet-notice-starting-equipment"
                        )
        can_mark_starting_items = is_admin
        starting_items_marked = character.starting_items_marked_done_at is not None

    ctx = {
        "character": character,
        "characters_url": reverse(
            "characters:index" if is_admin or is_gm else "characters:directory",
            args=[club.slug],
        ),
        "owner_name": character.owner.user.display_name,
        "can_view": can_view,
        "can_edit": can_view,
        "can_open_containers": bool(can_view and can_act(character) and not lock_reason),
        "can_adjust": is_admin or is_gm,
        "can_request_points": is_owner and not (is_admin or is_gm),
        "is_owner": is_owner,
        "can_sell_junk": (
            is_owner
            and selected is not None
            and character.pk == selected.pk
            and feature_enabled(character.club, "shops")
            and not sell_block_reason(character)
        ),
        "shop_block_reason": sell_block_reason(character),
        "can_handover": is_admin,
        "show_starting_animation": request.GET.get("starting_equipment") == "1",
        "can_request_starting_equipment": is_owner or is_admin or is_gm,
        "can_claim_starting_equipment": can_claim_starting_equipment,
        "starting_choices_url": starting_choices_url,
        "has_magic_options": template is not None and template.magic_options.exists(),
        "active_template": template,
        "lock_reason": lock_reason,
        "lock_url": lock_url,
        "can_mark_starting_items": can_mark_starting_items,
        "starting_items_marked": starting_items_marked,
        "show_lock_notice": bool(lock_reason) and not starting_items_marked,
        "show_magic_notice": False,
    }
    gear = unworn.UnwornGear()
    panel_only = request.GET.get("panel") == "1"
    if (
        can_view
        and not panel_only
        and life.can_act(character)
        and adjustments.can_adjust(request.user, character)
    ):
        gear = unworn.unworn_gear(character)
    ctx["unworn_gear"] = gear
    ctx["unworn_text"] = unworn.notice_text(gear)
    if can_view:
        ctx["custom_review"] = review_states(character)
        ctx["can_open_magic_step"] = (
            (is_owner or is_admin or is_gm)
            and magic_step_open(character, template)
            and not magic_claim_done(character)
        )
        ctx["show_magic_notice"] = ctx["can_open_magic_step"] and not starting_items_marked
        ctx["magic_step_url"] = reverse(
            "starting_equipment:magic_step", args=[club.slug, character.pk]
        )
    return ctx


def overview_context(request, character, shared):
    """Return the keys of the overview tab."""
    build = load_build(character)
    combat = combat_numbers(character, build=build)
    pp = combat["passive_perception"]
    junk_summary = get_junk_summary(character)
    return {
        "combat": combat,
        "attacks": attack_rows(character, build=build),
        "initiative": initiative_label(combat),
        "passive_perception": passive_perception_label(None if pp is None else pp - 10),
        "xp_progress": xp_progress(character),
        "coins": coin_summary(character),
        "junk_value": junk_summary["value"],
    }


def abilities_context(request, character, shared):
    """Return the keys of the abilities tab."""
    return {
        "abilities": ability_rows(character),
        "ability_groups": ability_groups(character),
    }


def features_context(request, character, shared):
    """Return the keys of the features tab (its partial reads only template tags)."""
    return {}


def spells_context(request, character, shared):
    """Return the keys of the spells tab (its partial reads only template tags)."""
    return {}


def _inventory_row_dicts(character, rows, can_open_containers, shops_on=False):
    row_values = inventory_values(rows)
    favorite_ids = favorite_item_ids(character)
    prefetch_related_objects([r.item for r in rows], "tags")
    containers_with_slots = set()
    if can_open_containers or shops_on:
        container_ids = [
            r.item.pk for r in rows if r.item.is_container and (shops_on or r.available > 0)
        ]
        containers_with_slots = set(
            ContainerSlot.objects.filter(container_id__in=container_ids)
            .order_by()
            .values_list("container_id", flat=True)
            .distinct()
        )
    row_dicts = []
    for r, v in zip(rows, row_values, strict=False):
        row_dicts.append(
            {
                "item": r.item,
                "owned": r.owned,
                "held": r.held,
                "available": r.available,
                "value_text": v["value_text"],
                "value_cp": v["value_cp"],
                "value_per_unit_text": v["value_per_unit_text"],
                "weight_text": v["weight_text"],
                "weight_hundredths": v["weight_hundredths"],
                "weight_rate_text": v["weight_rate_text"],
                "is_favorite": r.item.pk in favorite_ids,
                "stall_reason": (
                    stall_block_reason(r.item, has_slots=r.item.pk in containers_with_slots)
                    if shops_on
                    else ""
                ),
                "is_openable": (
                    can_open_containers
                    and r.item.is_container
                    and r.available > 0
                    and (
                        r.item.pk in containers_with_slots
                        or (r.item.coins_min_cp is not None and r.item.coins_max_cp is not None)
                    )
                ),
            }
        )
    return row_dicts


def _item_notes(character):
    notes = {}
    for item_pk, text in item_notes(character).items():
        first = text.split("\n")[0] if text else ""
        notes[item_pk] = {
            "text": text,
            "first": first[:120],
            "icon": "sticky-fill" if text else "sticky",
            "title": first[:120] if text else "Add your own note about this item.",
            "aria": "Edit note" if text else "Add note",
        }
    return notes


def _magic_slots(character):
    rarity_rank = {r: i for i, r in enumerate(MAGIC)}
    slots = list(character.magic_slots.select_related("item", "request").all())
    slots.sort(key=lambda slot: (rarity_rank.get(slot.rarity, 99), slot.position))
    for slot in slots:
        slot.state_label = {
            MagicStartingSlot.State.OPEN: "Pick an item",
            MagicStartingSlot.State.REQUESTED: "Waiting for a club admin to decide",
            MagicStartingSlot.State.PICKED: "Picked",
        }[slot.state]
        slot.decline_note = (
            slot.request.decision_note
            if slot.state == MagicStartingSlot.State.OPEN
            and slot.request_id
            and slot.request.status == MagicItemRequest.Status.DECLINED
            else None
        )
    return slots


FLASH_SESSION_KEY = "sheet_flash_items"


def mark_row_flash(request, character, item_pks):
    """Remember which inventory rows to flash on the next render of the sheet."""
    request.session[FLASH_SESSION_KEY] = {"character": character.pk, "items": list(item_pks)}


def pop_row_flash(request, character):
    """Return the item ids marked for this character, and forget them."""
    data = request.session.pop(FLASH_SESSION_KEY, None)
    if data and data.get("character") == character.pk:
        return data.get("items", [])
    return []


def inventory_context(request, character, shared):
    """Return the keys of the inventory tab."""
    club = request.club
    rows = inventory_rows(character)
    shops_on = feature_enabled(club, "shops")
    row_dicts = _inventory_row_dicts(
        character, rows, shared["can_open_containers"], shops_on=shops_on
    )
    junk_summary = get_junk_summary(character)
    weight_settings, _ = ClubWeightSettings.objects.get_or_create(club=character.club)
    total_hundredths, unweighted_count, unweighted_names = calculate_carried_weight(
        rows, character=character, club_weight_settings=weight_settings
    )
    capacity_hundredths = carrying_capacity(character)
    junk = {r.item.pk: r.quantity for r in junk_summary["rows"]}
    if feature_enabled(club, "quests"):
        needs = needed_by_open_quests(character) if junk_summary["rows"] else {}
        quest_needs = {pk: needs[pk] for pk in junk if pk in needs}
    else:
        quest_needs = {}
    if feature_enabled(club, "shops") and character.shop_open:
        shop_listed = for_sale_count(character)
    else:
        shop_listed = 0
    listed_ids = (
        {row.item.pk for row in listed_rows(character)}
        if shops_on and character.shop_open
        else set()
    )
    build = load_build(character)
    inventory_groups.decorate(
        character,
        row_dicts,
        user=request.user,
        is_owner=shared["is_owner"],
        attacks={row.item_id: row for row in attack_rows(character, build=build)},
        junk=junk,
        listed_ids=listed_ids,
        build=build,
    )
    groups, junk_fold = inventory_groups.group_rows(row_dicts)
    player_entries = character.player_items.for_club(club).all()
    ctx = {
        "gear_value_text": inventory_groups.gear_value(row_dicts),
        "inventory_filters": inventory_groups.filter_chips(row_dicts, len(player_entries)),
        "rows": row_dicts,
        "inventory_groups": groups,
        "junk_fold": junk_fold,
        "has_inventory_rows": bool(row_dicts),
        "carrying_total_hundredths": total_hundredths,
        "carrying_capacity_hundredths": capacity_hundredths,
        "carrying_line": format_carrying_line(total_hundredths, capacity_hundredths),
        "unweighted_count": unweighted_count,
        "unweighted_names": unweighted_names,
        "over_capacity": over_capacity(total_hundredths, capacity_hundredths),
        "junk": junk,
        "flash_item_pks": pop_row_flash(request, character),
        "notes": _item_notes(character),
        "quest_needs": quest_needs,
        "shop_listed": shop_listed,
        "starting_requests": character.starting_requests.select_related(
            "item", "decided_by"
        ).order_by("-created"),
        "magic_slots": _magic_slots(character),
        "player_entries": player_entries,
        "can_add_player_item": can_view_inventory(request.user, character),
    }
    template = shared["active_template"]
    if template is not None:
        ctx["starting_equipment_reasons"] = [
            reason
            for reason in explain_starting_equipment(character, template)
            if reason.code != "no_template"
        ]
    return ctx


def journal_context(request, character, shared):
    """Return the keys of the journal tab."""
    return {
        "recent_entries": (
            LedgerEntry.objects.filter(character=character)
            .select_related("created_by")
            .prefetch_related(
                Prefetch(
                    "lines",
                    queryset=LedgerLine.objects.select_related("item").order_by("id"),
                )
            )
            .order_by("-date", "-id")[:5]
        ),
    }


TAB_CONTEXTS_BY_KEY = {
    "overview": overview_context,
    "abilities": abilities_context,
    "features": features_context,
    "spells": spells_context,
    "inventory": inventory_context,
    "journal": journal_context,
}
