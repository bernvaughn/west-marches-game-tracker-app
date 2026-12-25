from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import redirect
from django.urls import reverse
from django.views.decorators.http import require_POST

from accounts.features import feature_enabled
from accounts.htmx import htmx_or_redirect, hx_response, is_htmx, render_modal_or_page
from accounts.permissions import club_member_required
from accounts.scoping import club_get_object_or_404
from items.models import Item
from ledger.services import held_items, item_quantities

from ..access import owns_character, require_inventory_access
from ..forms_junk import JunkForm
from ..junk import JunkError, set_junk
from ..life import (
    InventoryLocked,
    LifeError,
    inventory_lock_reason,
    inventory_lock_url,
    sell_block_reason,
)
from ..lock_ui import flash_lock
from ..models import Character, JunkMark
from ..player_shop import stall_block_reason
from ..sheet_tabs import sheet_return_url


@club_member_required
def junk(request, club_slug, pk, item_pk):
    character = club_get_object_or_404(request, Character, pk=pk)
    item = club_get_object_or_404(request, Item, pk=item_pk)
    require_inventory_access(request.user, character)
    owned = item_quantities(character).get(item.pk, 0)
    if owned < 1:
        raise Http404("The character owns none of this item.")
    sheet_url = sheet_return_url(request, character)
    if request.method == "POST":
        form = JunkForm(request.POST, owned=owned)
        if form.is_valid():
            try:
                set_junk(character, item, form.cleaned_data["quantity"], request.user)
            except JunkError as exc:
                form.add_error(None, str(exc))
            except LifeError as exc:
                if isinstance(exc, InventoryLocked):
                    flash_lock(request, exc)
                    return htmx_or_redirect(request, sheet_url)
                form.add_error(None, str(exc))
            else:
                message = f"Saved junk marks for {character.name}."
                if is_htmx(request):
                    return hx_response(
                        trigger={
                            "appModalClose": True,
                            "toast": {"message": message, "type": "success"},
                            "sheetInventoryChanged": True,
                        }
                    )
                messages.success(request, message)
                return redirect(sheet_url)
    else:
        reason = sell_block_reason(character)
        if reason:
            lock_reason = inventory_lock_reason(character)
            if lock_reason and reason == lock_reason:
                flash_lock(request, InventoryLocked(reason, inventory_lock_url(character)))
                return htmx_or_redirect(request, sheet_url)
            messages.error(request, reason)
            return htmx_or_redirect(request, sheet_url)
        mark = JunkMark.objects.filter(character=character, item=item).first()
        form = JunkForm(initial={"quantity": min(mark.quantity, owned) if mark else 0}, owned=owned)
    return render_modal_or_page(
        request,
        "player_characters/characters/_junk_modal.html",
        "player_characters/characters/junk.html",
        {"character": character, "item": item, "owned": owned, "form": form, "next_url": sheet_url},
    )


@require_POST
@club_member_required
def stall_item(request, club_slug, pk, item_pk):
    """Mark an item as junk and send the owner to the stall switch."""
    character = club_get_object_or_404(request, Character, pk=pk)
    item = club_get_object_or_404(request, Item, pk=item_pk)
    require_inventory_access(request.user, character)
    if not owns_character(request.user, character):
        raise PermissionDenied
    if not feature_enabled(request.club, "shops"):
        raise Http404("Shops are off.")
    url = (
        reverse("characters:detail", kwargs={"club_slug": club_slug, "pk": character.pk})
        + "?tab=inventory#sheet-stall"
    )
    reason = sell_block_reason(character)
    if reason:
        lock_reason = inventory_lock_reason(character)
        if lock_reason and reason == lock_reason:
            flash_lock(request, InventoryLocked(reason, inventory_lock_url(character)))
        else:
            messages.error(request, reason)
        return htmx_or_redirect(request, url)
    reason = stall_block_reason(item)
    if reason:
        messages.error(request, reason)
        return htmx_or_redirect(request, url)
    available = item_quantities(character).get(item.pk, 0) - held_items(character).get(item.pk, 0)
    if available < 1:
        messages.error(request, f"You have no {item.name} free to sell.")
        return htmx_or_redirect(request, url)
    mark = JunkMark.objects.filter(character=character, item=item).first()
    if mark and mark.quantity > 0:
        quantity = min(mark.quantity, available)
    else:
        quantity = available if item.is_stacked else 1
    try:
        set_junk(character, item, quantity, request.user)
    except (JunkError, LifeError) as exc:
        messages.error(request, str(exc))
        return htmx_or_redirect(request, url)
    if character.shop_open:
        messages.success(request, f"{item.name} is in your stall.")
    else:
        messages.success(
            request,
            f'{item.name} is marked as junk. Turn on "Sell my junk in my shop" '
            "to put it in your stall.",
        )
    return htmx_or_redirect(request, url)
