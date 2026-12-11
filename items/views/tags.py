"""Views for managing item tags (club admin only)."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.db.models import Count
from django.db.models.functions import Lower
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from accounts.htmx import hx_response, is_htmx, render_modal_or_page
from accounts.permissions import club_admin_required

from items.models import ItemTag
from items.tag_forms import ItemTagForm


@club_admin_required
def tag_list(request, club_slug=None):
    """List all item tags for the club, with item counts."""
    tags = (
        ItemTag.objects.filter(club=request.club)
        .annotate(item_count=Count("items"))
        .order_by("retired", Lower("name"))
    )
    ctx = {
        "club": request.club,
        "tags": tags,
    }
    return render(request, "items/tags/list.html", ctx)


def _tag_form_view(request, instance=None, club_slug=None):
    """Shared form view for creating or editing a tag."""
    is_create = instance is None
    club = request.club

    def render_form(form, status=200):
        ctx = {
            "club": club,
            "form": form,
            "is_create": is_create,
            "page_title": "New tag" if is_create else f"Rename {instance}",
        }
        if not is_create:
            ctx["tag"] = instance
        return render_modal_or_page(
            request,
            "items/tags/_form_modal.html",
            "items/tags/form.html",
            ctx,
            status=status,
        )

    if request.method == "GET":
        return render_form(ItemTagForm(club, instance=instance))

    # POST
    form = ItemTagForm(club, request.POST, instance=instance)
    if form.is_valid():
        try:
            form.save()
        except IntegrityError:
            # Race condition: another request created the same name.
            # The transaction is now broken; we can't recover here.
            # Re-raise to let Django handle it (will show 500 in production,
            # but form validation catches 99% of duplicates).
            raise
        else:
            verb = "created" if is_create else "renamed"
            messages.success(request, f"Tag {verb}.")
            if is_htmx(request):
                return hx_response(trigger={"tagsChanged": True, "appModalClose": True})
            return redirect("items:tags", club_slug=request.club.slug)

    # Invalid form
    return render_form(form, status=400 if is_htmx(request) else 200)


@club_admin_required
def tag_create(request, club_slug=None):
    """Create a new tag (modal GET, modal POST)."""
    return _tag_form_view(request, instance=None)


@club_admin_required
def tag_rename(request, pk, club_slug=None):
    """Rename a tag (modal GET, modal POST)."""
    tag = get_object_or_404(ItemTag.objects.filter(club=request.club), pk=pk)
    return _tag_form_view(request, instance=tag)


@club_admin_required
@require_POST
def tag_retire(request, pk, club_slug=None):
    """Retire a tag (POST only)."""
    tag = get_object_or_404(ItemTag.objects.filter(club=request.club), pk=pk)
    tag.retired = True
    tag.save(update_fields=["retired"])
    messages.success(request, "Tag retired.")
    if is_htmx(request):
        return hx_response(trigger={"tagsChanged": True})
    return redirect("items:tags", club_slug=club_slug)


@club_admin_required
@require_POST
def tag_restore(request, pk, club_slug=None):
    """Restore a retired tag (POST only)."""
    tag = get_object_or_404(ItemTag.objects.filter(club=request.club), pk=pk)
    tag.retired = False
    tag.save(update_fields=["retired"])
    messages.success(request, "Tag restored.")
    if is_htmx(request):
        return hx_response(trigger={"tagsChanged": True})
    return redirect("items:tags", club_slug=club_slug)


@club_admin_required
def tag_delete(request, pk, club_slug=None):
    """Delete a tag: GET shows confirm with item count, POST deletes."""
    tag = get_object_or_404(ItemTag.objects.filter(club=request.club), pk=pk)

    # Count items using this tag (for the confirm message)
    item_count = tag.items.count()

    if request.method == "GET":
        ctx = {
            "club": request.club,
            "tag": tag,
            "item_count": item_count,
            "confirm_url": reverse("items:tag_delete", args=[request.club.slug, pk]),
            "list_url": reverse("items:tags", args=[request.club.slug]),
            "page_title": f"Delete {tag}?",
        }
        return render_modal_or_page(
            request,
            "items/tags/_delete_modal.html",
            "items/tags/delete.html",
            ctx,
        )

    # POST - re-count and delete
    item_count = tag.items.count()
    tag_name = str(tag)
    tag.delete()
    messages.success(request, f"Deleted {tag_name}. Removed from {item_count} items.")
    if is_htmx(request):
        return hx_response(trigger={"tagsChanged": True, "appModalClose": True})
    return redirect("items:tags", club_slug=request.club.slug)