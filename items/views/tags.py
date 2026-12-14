"""Views for managing item tags (club admin only)."""

from django.contrib import messages
from django.core.exceptions import TooManyFieldsSent
from django.db import IntegrityError, transaction
from django.db.models import Count
from django.db.models.functions import Lower
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from accounts.htmx import hx_response, is_htmx, render_modal_or_page
from accounts.permissions import club_admin_required
from items.enchanting import is_generated
from items.models import Item, ItemTag
from items.services import _gate_choices_for_tag, _gate_refusal_message
from items.tag_forms import ItemTagForm
from items.where_used import tag_usage


@club_admin_required
def tag_list(request, club_slug=None):
    """List all item tags for the club, with item counts."""
    tags = (
        ItemTag.objects.filter(club=request.club)
        .annotate(item_count=Count("items"))
        .order_by("retired", Lower("name"))
    )
    # Warn about retired tags that still gate adventure choices.
    gated_retired_tags = []
    for tag in tags.filter(retired=True):
        if _gate_choices_for_tag(tag).exists():
            usage = tag_usage(request.club, tag, can_see_gm=True)
            gated_retired_tags.append(
                {
                    "tag": tag,
                    "gate_total": usage["total"],
                    "gate_rows": usage["rows"],
                }
            )
    ctx = {
        "club": request.club,
        "tags": tags,
        "gated_retired_tags": gated_retired_tags,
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
            with transaction.atomic():
                form.save()
        except IntegrityError:
            form.add_error("name", "A tag with this name already exists.")
            return render_form(form, status=400 if is_htmx(request) else 200)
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
    if _gate_choices_for_tag(tag).exists():
        messages.error(request, _gate_refusal_message(tag, "tag"))
        if is_htmx(request):
            return hx_response(trigger={"tagsChanged": True}, status=400)
        return redirect("items:tags", club_slug=request.club.slug)
    tag.retired = True
    tag.save(update_fields=["retired"])
    messages.success(request, "Tag retired.")
    if is_htmx(request):
        return hx_response(trigger={"tagsChanged": True})
    return redirect("items:tags", club_slug=request.club.slug)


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
    return redirect("items:tags", club_slug=request.club.slug)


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
    if _gate_choices_for_tag(tag).exists():
        messages.error(request, _gate_refusal_message(tag, "tag"))
        if is_htmx(request):
            return hx_response(trigger={"tagsChanged": True}, status=400)
        return redirect("items:tags", club_slug=request.club.slug)

    item_count = tag.items.count()
    tag_name = str(tag)
    tag.delete()
    messages.success(request, f"Deleted {tag_name}. Removed from {item_count} items.")
    if is_htmx(request):
        return hx_response(trigger={"tagsChanged": True, "appModalClose": True})
    return redirect("items:tags", club_slug=request.club.slug)


BULK_TAG_LIMIT = 500


def _count_text(n):
    return f"{n} item" if n == 1 else f"{n} items"


def _bulk_redirect(request):
    target = request.POST.get("next") if not _too_many(request) else None
    if target and url_has_allowed_host_and_scheme(
        target, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return redirect(target)
    return redirect("items:index", club_slug=request.club.slug)


def _too_many(request):
    try:
        request.POST  # noqa: B018
    except TooManyFieldsSent:
        return True
    return False


@club_admin_required
@require_POST
def bulk_tag(request, club_slug=None):
    """Add one active club tag to the ticked items."""
    try:
        raw_ids = request.POST.getlist("items")
        tag_pk = request.POST.get("tag", "")
    except TooManyFieldsSent:
        messages.error(
            request, f"Tick at most {BULK_TAG_LIMIT} items at a time. Search to narrow the list."
        )
        return _bulk_redirect(request)
    ids = set()
    for raw in raw_ids:
        try:
            ids.add(int(raw))
        except (TypeError, ValueError):
            continue
    if not ids:
        messages.error(request, "Tick at least one item.")
        return _bulk_redirect(request)
    if len(ids) > BULK_TAG_LIMIT:
        messages.error(
            request, f"Tick at most {BULK_TAG_LIMIT} items at a time. Search to narrow the list."
        )
        return _bulk_redirect(request)
    tag = None
    if tag_pk.isdigit():
        tag = ItemTag.objects.filter(club=request.club, retired=False, pk=int(tag_pk)).first()
    if tag is None:
        messages.error(request, "Choose an active tag.")
        return _bulk_redirect(request)
    items = list(Item.objects.filter(club=request.club, pk__in=ids))
    have = set(tag.items.filter(pk__in=[i.pk for i in items]).values_list("pk", flat=True))
    skipped = [i for i in items if is_generated(i)]
    already = [i for i in items if not is_generated(i) and i.pk in have]
    to_add = [i for i in items if not is_generated(i) and i.pk not in have]
    if to_add:
        with transaction.atomic():
            tag.items.add(*to_add)
    parts = [f"Tagged {_count_text(len(to_add))} with {tag.name}."]
    if already:
        parts.append(f"{len(already)} already had it.")
    if skipped:
        parts.append(f"{len(skipped)} skipped: generated items take their tags from the base item.")
    messages.success(request, " ".join(parts))
    return _bulk_redirect(request)
