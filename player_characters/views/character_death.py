"""Views for character death and undo actions."""

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.html import format_html
from django.views.decorators.http import require_POST

from accounts.htmx import htmx_or_redirect, is_htmx
from accounts.permissions import club_member_required
from accounts.plan_limits import LimitReached
from accounts.scoping import club_get_object_or_404
from core.redirects import safe_next_url

from ..character_death_forms import DeathForm
from ..death_permissions import can_mark_dead, can_undo_death
from ..life import LifeError, mark_dead, undo_death
from ..models import Character


@club_member_required
def death(request, club_slug, pk):
    """Mark a character as dead (GET shows modal, POST processes form)."""
    character = club_get_object_or_404(request, Character, pk=pk)

    # Permission check
    if not can_mark_dead(request.user, character):
        raise PermissionDenied

    sheet_url = redirect("characters:detail", club_slug=club_slug, pk=character.pk).url
    next_url = safe_next_url(request, request.POST.get("next") or request.GET.get("next"))

    # Already dead - refuse with message
    if character.is_dead:
        if request.method == "POST":
            messages.error(request, f"{character.name} is already dead.")
            return htmx_or_redirect(request, sheet_url)
        # For HTMX GET, show modal with error
        if is_htmx(request):
            form = DeathForm({}, club=request.club)
            form.add_error(None, f"{character.name} is already dead.")
            return render(
                request,
                "player_characters/characters/_death_modal.html",
                {"character": character, "form": form, "next_url": next_url},
            )
        # Non-HTMX GET redirects to sheet
        messages.error(request, f"{character.name} is already dead.")
        return redirect(sheet_url)

    if request.method == "POST":
        form = DeathForm(request.POST, club=request.club)
        if form.is_valid():
            try:
                mark_dead(
                    character,
                    by=request.membership,
                    died_on=form.cleaned_data["died_on"],
                    note=form.cleaned_data["note"],
                )
            except LifeError as exc:
                form.add_error(None, str(exc))
            else:
                messages.success(request, f"{character.name} is marked as dead.")
                return htmx_or_redirect(request, next_url or sheet_url)

        # Form invalid - re-render modal for HTMX, redirect for non-HTMX
        if is_htmx(request):
            return render(
                request,
                "player_characters/characters/_death_modal.html",
                {"character": character, "form": form, "next_url": next_url},
            )
        messages.error(request, "That did not save. Check the form and try again.")
        return redirect(sheet_url)

    # GET - show modal for HTMX, redirect for non-HTMX
    form = DeathForm(club=request.club)
    if is_htmx(request):
        return render(
            request,
            "player_characters/characters/_death_modal.html",
            {"character": character, "form": form, "next_url": next_url},
        )
    return redirect(sheet_url)


@club_member_required
@require_POST
def death_undo(request, club_slug, pk):
    """Undo a character's death (POST only)."""
    character = club_get_object_or_404(request, Character, pk=pk)

    # A dead character follows the 24-hour / own-mark rules. A living one is refused by
    # undo_death with a message, but only people who could mark it dead may reach that.
    allowed = (
        can_undo_death(request.user, character)
        if character.is_dead
        else can_mark_dead(request.user, character)
    )
    if not allowed:
        raise PermissionDenied

    sheet_url = redirect("characters:detail", club_slug=club_slug, pk=character.pk).url

    try:
        undo_death(character, by=request.membership)
    except LifeError as exc:
        messages.error(request, str(exc))
        return htmx_or_redirect(request, sheet_url)
    except LimitReached as exc:
        messages.error(
            request,
            format_html('{} <a href="{}">See the plans</a>', exc.message, reverse("plans")),
        )
        return htmx_or_redirect(request, sheet_url)

    messages.success(request, f"{character.name} is back in play.")
    return htmx_or_redirect(request, sheet_url)
