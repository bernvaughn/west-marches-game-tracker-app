from django.contrib import messages
from django.shortcuts import redirect, render

from accounts.permissions import admin_or_gm_required
from accounts.scoping import club_get_object_or_404
from core.once import DUPLICATE_MESSAGE, DuplicateSubmit
from items.models import Item
from ledger import transfers
from ledger.parcels import MAX_LINES
from ledger.services import LedgerError, available_coins, available_items, recent_changes

from ..forms import formset_lines, item_line_formset
from ..forms_transfer import TransferForm
from ..models import Character
from .character_adjust import _save_once


def _rows(request, held):
    """Return how many item rows the page needs."""
    if request.method == "POST":
        try:
            posted = int(request.POST.get("items-TOTAL_FORMS", 3))
        except (TypeError, ValueError):
            return 3
        return max(3, min(MAX_LINES, posted))
    return max(3, min(held, MAX_LINES))


def _save(request, character, dead, form, formset, action):
    """Validate and write the move or removal. Return the success message or None."""
    if not (form.is_valid() and formset.is_valid()):
        return None
    if action == "remove" and not dead:
        form.add_error(None, "Only a dead character's things can be removed here.")
        return None
    target = form.cleaned_data["target"]
    if action != "remove" and target is None:
        form.add_error("target", "Choose a character.")
        return None
    coins = form.cleaned_data.get("coins") or 0
    lines = formset_lines(formset, 1)
    note = form.cleaned_data["note"]
    try:
        if action == "remove":
            transfers.remove(
                club=request.club,
                source=character,
                coins=coins,
                item_lines=lines,
                actor=request.user,
                note=note,
            )
            return f"Removed from {character.name}."
        transfers.transfer(
            club=request.club,
            source=character,
            target=target,
            coins=coins,
            item_lines=lines,
            actor=request.user,
            note=note,
            allow_dead_source=dead,
        )
    except LedgerError as exc:
        form.add_error(None, str(exc))
        return None
    return f"Moved from {character.name} to {target.name}."


@admin_or_gm_required
def transfer(request, club_slug, pk):
    character = club_get_object_or_404(request, Character, pk=pk)
    dead = character.is_dead
    avail = available_items(character)
    items = Item.objects.for_club(request.club).filter(
        pk__in=[i for i, q in avail.items() if q > 0]
    )
    post = request.method == "POST"
    form = TransferForm(request.POST if post else None, club=request.club, source=character)
    formset = item_line_formset(
        items,
        request.POST if post else None,
        extra=_rows(request, items.count()),
        club=request.club,
    )
    if post:
        action = "remove" if request.POST.get("action") == "remove" else "move"
        result = {}

        def save():
            result["message"] = _save(request, character, dead, form, formset, action)
            return result["message"] is not None

        try:
            saved = _save_once(request, save)
        except DuplicateSubmit:
            messages.info(request, DUPLICATE_MESSAGE)
            return redirect("characters:transfer", club_slug=club_slug, pk=character.pk)
        if saved:
            messages.success(request, result["message"])
            return redirect("characters:detail", club_slug=club_slug, pk=character.pk)
    available = [
        (item, avail[item.pk], item.unit_name if item.is_stacked else "")
        for item in items.order_by("name")
    ]
    return render(
        request,
        "player_characters/characters/transfer.html",
        {
            "character": character,
            "dead": dead,
            "form": form,
            "formset": formset,
            "recent": recent_changes(character, club=request.club),
            "coins_available": available_coins(character),
            "available": available,
        },
    )
