"""Shared view helpers for the subclass and feat admin pages."""

from types import SimpleNamespace

from django.contrib import messages
from django.db import IntegrityError
from django.db.models import ProtectedError
from django.http import HttpResponse
from django.shortcuts import redirect, render

from accounts.htmx import hx_response, is_htmx, render_modal_or_page
from character_options.forms_effects import is_hint_action
from character_options.services import content_delete_blocker, move_option
from character_options.srd_credit import credits_for

SUBCLASS_KIND = SimpleNamespace(singular="Subclass", plural="Subclasses")
FEAT_KIND = SimpleNamespace(singular="Feat", plural="Feats")


def srd_context(rows):
    """Context for the SRD credit line: shown when any listed row is SRD."""
    credits = credits_for(row.edition for row in rows if row.is_srd)
    return {
        "srd_credits": credits,
        "show_srd_credit": bool(credits),
        "srd_has_edits": any(row.is_srd and getattr(row, "srd_edited", False) for row in rows),
    }


def form_view(request, club, *, form_class, form_kwargs, instance, kind_obj, list_url):
    """Create or edit a content row through a modal or a plain page."""
    is_create = instance is None

    def render_form(form, status=200):
        ctx = {
            "club": club,
            "kind_obj": kind_obj,
            "form": form,
            "is_create": is_create,
            "option": instance,
            "list_url": list_url,
            "page_title": f"New {kind_obj.singular}" if is_create else f"Edit {instance}",
        }
        return render_modal_or_page(
            request,
            "character_options/_content_form_modal.html",
            "character_options/content_form.html",
            ctx,
            status=status,
        )

    if request.method != "POST":
        return render_form(form_class(instance=instance, **form_kwargs))

    form = form_class(request.POST, instance=instance, **form_kwargs)
    if is_hint_action(request.POST) and hasattr(form, "with_hint_action"):
        return render_form(form.with_hint_action(request.POST))
    if form.is_valid():
        try:
            form.save()
        except IntegrityError:
            form.add_error("name", f"A {kind_obj.singular.lower()} with this name already exists.")
        else:
            verb = "created." if is_create else "updated."
            messages.success(request, f"{kind_obj.singular} {verb}")
            if is_htmx(request):
                return hx_response(trigger={"optionsChanged": True, "appModalClose": True})
            return redirect(list_url)
    return render_form(form, status=400 if is_htmx(request) else 200)


def set_active(request, obj, kind_obj, list_url, active):
    """Archive or restore a content row (POST only)."""
    obj.is_active = active
    obj.save(update_fields=["is_active"])
    messages.success(request, f"{kind_obj.singular} {'restored' if active else 'archived'}.")
    return redirect(list_url)


def delete_view(request, club, obj, *, kind_obj, list_url, confirm_url):
    """Confirm and delete a content row, unless a pick or its history uses it."""
    blocker = content_delete_blocker(obj)
    ctx = {
        "club": club,
        "kind_obj": kind_obj,
        "option": obj,
        "blocker": blocker,
        "confirm_url": confirm_url,
        "list_url": list_url,
        "page_title": f"Delete {obj}?",
    }
    if request.method == "GET":
        return render_modal_or_page(
            request,
            "character_options/_delete_modal.html",
            "character_options/delete.html",
            ctx,
        )
    if not blocker:
        try:
            obj.delete()
        except ProtectedError:
            blocker = "Used by recorded picks. Archive it instead."
    if blocker:
        if is_htmx(request):
            ctx["blocker"] = blocker
            return render(request, "character_options/_delete_modal.html", ctx, status=400)
        messages.error(request, blocker)
        return redirect(list_url)
    messages.success(request, f"{kind_obj.singular} deleted.")
    if is_htmx(request):
        return hx_response(trigger={"optionsChanged": True, "appModalClose": True})
    return redirect(list_url)


def move_view(request, obj, list_url, queryset=None):
    """Move a content row up or down (POST only)."""
    direction = request.POST.get("direction")
    if direction not in ("up", "down"):
        return HttpResponse(status=400)
    move_option(obj, direction, queryset=queryset)
    return redirect(list_url)
