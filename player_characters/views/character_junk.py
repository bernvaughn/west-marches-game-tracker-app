from django.contrib import messages
from django.http import Http404
from django.shortcuts import redirect

from accounts.htmx import htmx_or_redirect, hx_response, is_htmx, render_modal_or_page
from accounts.permissions import club_member_required
from accounts.scoping import club_get_object_or_404
from items.models import Item
from ledger.services import item_quantities

from ..access import require_inventory_access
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
