"""Review inbox views.

This module contains the views for the review inbox functionality.
"""

from __future__ import annotations

from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.translation import gettext_lazy as _
from django.views.decorators.http import require_POST
from django.views.decorators.require import require_slash

from django.contrib import messages
from django.db import transaction

from .review_inbox import (
    InboxItem,
    InboxSource,
    InboxSourceRegistry,
    InboxDecisionError,
    register_source,
    sources_for,
    source_for,
)
from accounts.apps import is_gm_or_admin


@login_required
def review_inbox(request):
    """Review inbox list view."""
    if not is_gm_or_admin(request):
        raise Http404(_("Not authorized"))

    source_filter = request.GET.get("source")
    if source_filter:
        source = source_for(request, source_filter)
        if not source:
            raise Http404(_("Source not found"))

    # Get visible sources in registration order
    visible_sources = sources_for(request)

    # Collect items from all visible sources
    items = []
    for source in visible_sources:
        items.extend(source.items(request))

    # Sort by created date, then source, then item_key
    items.sort(key=lambda item: (item.created, source_filter or "", item.item_key))

    # Count items per source for filter links
    source_counts = {}
    for source in visible_sources:
        count = sum(1 for item in source.items(request))
        source_counts[source.key] = count

    context = {
        "items": items,
        "source_filter": source_filter,
        "visible_sources": visible_sources,
        "source_counts": source_counts,
    }
    return render(request, "accounts/templates/accounts/review_inbox/page.html", context)


@login_required
def review_inbox_preview(request, source: str, item_key: str):
    """Preview view for a specific item."""
    if not is_gm_or_admin(request):
        raise Http404(_("Not authorized"))

    source_obj = source_for(request, source)
    if not source_obj:
        raise Http404(_("Source not found"))

    item = None
    for item_candidate in source_obj.items(request):
        if item_candidate.item_key == item_key:
            item = item_candidate
            break

    if not item:
        raise Http404(_("Item not found"))

    try:
        html = source_obj.preview(request, item_key)
    except InboxDecisionError:
        raise Http404(_("Item not found"))

    context = {
        "item": item,
        "source": source_obj,
        "html": html,
    }
    return render(request, "accounts/templates/accounts/review_inbox/_preview.html", context)


@require_POST
@login_required
def review_inbox_decide(request, source: str, item_key: str):
    """Decide view for a specific item."""
    if not is_gm_or_admin(request):
        raise Http404(_("Not authorized"))

    source_obj = source_for(request, source)
    if not source_obj:
        raise Http404(_("Source not found"))

    item = None
    for item_candidate in source_obj.items(request):
        if item_candidate.item_key == item_key:
            item = item_candidate
            break

    if not item:
        # Show "already decided" toast and return list
        messages.warning(request, InboxDecisionError(ALREADY_DECIDED).message)
        return redirect(reverse("accounts:review_inbox") + f"?source={source}")

    action = request.POST.get("action")
    reason = request.POST.get("reason", "").strip()[:500]

    if action not in ("approve", "reject"):
        messages.error(request, _("Invalid action"))
        return redirect(reverse("accounts:review_inbox") + f"?source={source}")

    # Check quick flags
    if action == "approve" and not item.quick_approve:
        messages.warning(request, _("Quick approve is not allowed for this item"))
        return redirect(reverse("accounts:review_inbox") + f"?source={source}")

    if action == "reject" and not item.quick_reject:
        messages.warning(request, _("Quick reject is not allowed for this item"))
        return redirect(reverse("accounts:review_inbox") + f"?source={source}")

    try:
        with transaction.atomic():
            text = source_obj.decide(request, item_key, action, reason)
    except InboxDecisionError as e:
        messages.warning(request, e.message)
        return redirect(reverse("accounts:review_inbox") + f"?source={source}")

    # Return refreshed list with toast
    return render(
        request,
        "accounts/templates/accounts/review_inbox/_list.html",
        {
            "items": [item for item in source_obj.items(request)],  # Re-fetch sorted items
            "source_filter": source,
            "visible_sources": sources_for(request),
            "source_counts": {
                s.key: sum(1 for i in s.items(request)) for s in sources_for(request)
            },
            "toast": {
                "type": "success" if action == "approve" else "warning",
                "message": text,
            },
        },
    )


def render(request, template_name, context, **extra_context):
    """Helper to render a template with additional context."""
    from django.template.loader import render_to_string
    from django.http import HttpResponse
    from django.views.decorators.http import require_slash

    # For HTMX responses
    if "htmx" in request.META.get("HTTP_ACCEPT", ""):
        html = render_to_string(template_name, context)
        response = HttpResponse(html)
        response["HX-Trigger"] = extra_context.get("toast", {})
        return response

    return render(request, template_name, context, **extra_context)
