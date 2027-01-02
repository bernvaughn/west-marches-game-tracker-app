from urllib.parse import urlsplit

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import redirect
from django.utils.html import format_html

from accounts.htmx import htmx_or_redirect, in_place_or_redirect, is_htmx, render_modal_or_page
from accounts.permissions import club_member_required
from accounts.scoping import club_get_object_or_404
from items.models import Item
from items.services import StackedPricingService
from ledger.services import LedgerError, available_items, recent_changes, record
from player_characters.life import InventoryLocked

from ..access import owns_character
from ..consume import consume_lines, require_can_consume
from ..forms_consume import PlayerConsumeForm
from ..models import Character
from ..sheet_context import mark_row_flash


@club_member_required
def player_consume(request, club_slug, pk, item_pk):
    character = club_get_object_or_404(request, Character, pk=pk)
    item = club_get_object_or_404(request, Item, pk=item_pk)
    if not owns_character(request.user, character):
        raise PermissionDenied
    available = available_items(character).get(item.pk, 0)
    if available < 1:
        raise Http404("The character has none of this item available.")

    # Inventory lock check: block player consume for locked characters.
    lock_reason = ""
    lock_url = ""
    try:
        require_can_consume(character)
    except InventoryLocked as exc:
        lock_reason = str(exc)
        lock_url = exc.url

    sheet = redirect("characters:detail", club_slug=club_slug, pk=character.pk)
    sheet_url = sheet.url
    if request.method == "POST":
        if lock_reason:
            # Locked: for HTMX show modal with reason; for plain POST redirect with message.
            if is_htmx(request):
                return render_modal_or_page(
                    request,
                    "player_characters/characters/_consume_modal.html",
                    "player_characters/characters/player_consume.html",
                    {
                        "character": character,
                        "item": item,
                        "available": available,
                        "form": None,
                        "recent": recent_changes(character, club=request.club),
                        "lock_reason": lock_reason,
                        "lock_url": lock_url,
                    },
                )
            messages.error(
                request, format_html('{} <a href="{}">Claim now</a>', lock_reason, lock_url)
            )
            return redirect(sheet_url)
        form = PlayerConsumeForm(request.POST, item=item, available=available)
        if form.is_valid():
            quantity = form.cleaned_data["quantity"]
            # Second lock check before recording (defense in depth).
            try:
                require_can_consume(character)
            except InventoryLocked as exc:
                lock_reason = str(exc)
                lock_url = exc.url
                if is_htmx(request):
                    return render_modal_or_page(
                        request,
                        "player_characters/characters/_consume_modal.html",
                        "player_characters/characters/player_consume.html",
                        {
                            "character": character,
                            "item": item,
                            "available": available,
                            "form": None,
                            "recent": recent_changes(character, club=request.club),
                            "lock_reason": lock_reason,
                            "lock_url": lock_url,
                        },
                    )
                messages.error(
                    request, format_html('{} <a href="{}">Claim now</a>', lock_reason, lock_url)
                )
                return redirect(sheet_url)
            try:
                lines = consume_lines(item, quantity, form.cleaned_data.get("keep_leftover", False))
                record(
                    character,
                    "consumed",
                    lines,
                    note=form.cleaned_data["note"],
                    actor=request.user,
                )
            except LedgerError as exc:
                form.add_error(None, str(exc))
            else:
                message = f"Consumed {StackedPricingService.unit_label(item, quantity)}."
                leftover = form.leftover
                if leftover is not None and form.cleaned_data.get("keep_leftover"):
                    kept = quantity * item.leaves_behind_qty
                    message += f" Kept {StackedPricingService.unit_label(leftover, kept)}."
                came_from = urlsplit(request.headers.get("HX-Current-URL", "")).path
                if is_htmx(request) and came_from == sheet_url:
                    mark_row_flash(request, character, [item.pk])
                    return in_place_or_redirect(
                        request, sheet_url, message=message, events=("sheetInventoryChanged",)
                    )
                messages.success(request, message)
                return htmx_or_redirect(request, sheet_url)
    else:
        form = PlayerConsumeForm(item=item, available=available)
    return render_modal_or_page(
        request,
        "player_characters/characters/_consume_modal.html",
        "player_characters/characters/player_consume.html",
        {
            "character": character,
            "item": item,
            "available": available,
            "form": form,
            "recent": recent_changes(character, club=request.club),
            "lock_reason": lock_reason,
            "lock_url": lock_url,
        },
    )
