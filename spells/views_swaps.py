"""The spell swap page: swap one pick for another, or skip the swap."""

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from accounts.permissions import club_member_required
from accounts.scoping import club_get_object_or_404
from player_characters import levelup

from . import pick_service, swaps
from .forms_picks import SwapForm
from .models import CharacterSpell, SpellSwapOffer
from .views_picks import _load, _page_url


def _render(request, character, offer, form, status=200):
    ctx = {
        "character": character,
        "offer": offer,
        "form": form,
        "club": request.club,
        "page_url": _page_url(request, character),
        "history_url": reverse("spells:history", args=[request.club.slug, character.pk]),
    }
    return render(request, "spells/swap.html", ctx, status=status)


def _form(character, offer, data=None):
    old, new = swaps.options(character, offer)
    return SwapForm(data, old_picks=old, new_spells=new)


@club_member_required
@require_http_methods(["GET", "POST"])
def swap(request, club_slug, pk, offer_pk):
    """Show the offer (GET), swap a pick (action=swap) or skip the offer (action=skip)."""
    character = _load(request, pk)
    offer = club_get_object_or_404(request, SpellSwapOffer, pk=offer_pk, character=character)
    membership = getattr(request, "membership", None)
    if not pick_service.may_choose(membership, character):
        raise PermissionDenied
    if request.method != "POST":
        form = _form(character, offer) if offer.state == "open" else None
        return _render(request, character, offer, form)
    form = _form(character, offer, request.POST)
    try:
        if request.POST.get("action") == "skip":
            swaps.skip(offer, by=membership)
            messages.success(request, "The swap is skipped.")
        else:
            if offer.state != "open":
                raise ValidationError("You already used the swap for this level.")
            if not form.is_valid():
                raise ValidationError("Choose one spell to swap out and one to swap in.")
            old = CharacterSpell.objects.filter(
                pk=form.cleaned_data["old"], character=character
            ).first()
            if old is None:
                raise ValidationError("That spell was already removed.")
            swaps.swap(offer, old, form.cleaned_data["new"], by=membership)
            messages.success(request, "The spell is swapped.")
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
        offer.refresh_from_db()
        return _render(request, character, offer, form, status=400)
    following = swaps.open_offers(character).first()
    if following is not None:
        return redirect("spells:swap", club_slug, character.pk, following.pk)
    return levelup.redirect_after_save(
        request, character, "spell_swap", _page_url(request, character)
    )
