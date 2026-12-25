from django.contrib import messages
from django.shortcuts import redirect
from django.views.decorators.http import require_POST

from accounts.htmx import htmx_or_redirect
from accounts.permissions import club_member_required
from accounts.scoping import club_get_object_or_404

from ..access import require_inventory_access
from ..life import inventory_lock_reason, inventory_lock_url, sell_block_reason
from ..lock_ui import InventoryLocked, flash_lock
from ..models import Character


@require_POST
@club_member_required
def shop_toggle(request, club_slug, pk):
    character = club_get_object_or_404(request, Character, pk=pk)
    require_inventory_access(request.user, character)
    turn_on = request.POST.get("shop_open") == "on"
    sheet = redirect("characters:detail", club_slug=club_slug, pk=character.pk)
    sheet_url = sheet.url + "?tab=inventory#sheet-inventory"
    if turn_on:
        reason = sell_block_reason(character)
        if reason:
            lock_reason = inventory_lock_reason(character)
            if lock_reason and reason == lock_reason:
                flash_lock(request, InventoryLocked(reason, inventory_lock_url(character)))
            else:
                messages.error(request, reason)
            return htmx_or_redirect(request, sheet_url)
    character.shop_open = turn_on
    character.save(update_fields=["shop_open"])
    messages.success(
        request,
        f"{character.name}'s stall is {'open' if character.shop_open else 'closed'}.",
    )
    return htmx_or_redirect(request, sheet_url)
