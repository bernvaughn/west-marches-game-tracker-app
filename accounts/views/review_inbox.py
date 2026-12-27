"""Review inbox views: one list of waiting items from every registered source."""

from __future__ import annotations

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import Http404, HttpResponseBadRequest
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.safestring import mark_safe
from django.views.decorators.http import require_POST

from accounts.apps import is_gm_or_admin
from accounts.htmx import is_htmx, set_hx_headers
from accounts.review_inbox import (
    ACTIONS,
    ALREADY_DECIDED,
    OPEN_PAGE,
    InboxDecisionError,
    source_for,
    sources_for,
)

REASON_MAX = 500


def _gate(request):
    if not is_gm_or_admin(request):
        raise Http404("Not found")


def _collect(request, source_key):
    """Return (sources, items, counts) for the chosen filter. Items are oldest first."""
    sources = sources_for(request)
    counts = []
    items = []
    for source in sources:
        found = source.items(request)
        counts.append((source, len(found)))
        if not source_key or source.key == source_key:
            items.extend(found)
    items.sort(key=lambda i: (i.created, i.source, i.item_key))
    return counts, items


def _list_context(request, source_key):
    counts, items = _collect(request, source_key)
    labels = {s.key: s.label for s, _n in counts}
    rows = [(item, labels.get(item.source, item.source)) for item in items]
    return {
        "source_counts": counts,
        "rows": rows,
        "total": sum(n for _s, n in counts),
        "source_filter": source_key,
    }


def _filter_key(request, value):
    value = (value or "").strip()
    if value and source_for(request, value) is None:
        raise Http404("Not found")
    return value


@login_required
def review_inbox(request, club_slug):
    _gate(request)
    source_key = _filter_key(request, request.GET.get("source"))
    ctx = _list_context(request, source_key)
    template = (
        "accounts/review_inbox/_list.html"
        if is_htmx(request)
        else "accounts/review_inbox/page.html"
    )
    return render(request, template, ctx)


def _find_item(source, request, item_key):
    for item in source.items(request):
        if item.item_key == item_key:
            return item
    return None


@login_required
def review_inbox_preview(request, club_slug, source, item_key):
    _gate(request)
    src = source_for(request, source)
    if src is None:
        raise Http404("Not found")
    item = _find_item(src, request, item_key)
    if item is None:
        raise Http404("Not found")
    try:
        html = src.preview(request, item_key)
    except InboxDecisionError as exc:
        raise Http404(str(exc)) from exc
    ctx = {
        "item": item,
        "source": src,
        "html": mark_safe(html),  # noqa: S308 - the source returns safe HTML
        "source_filter": _filter_key(request, request.GET.get("filter")),
    }
    return render(request, "accounts/review_inbox/_preview.html", ctx)


@login_required
@require_POST
def review_inbox_decide(request, club_slug):
    _gate(request)
    action = request.POST.get("action", "")
    if action not in ACTIONS:
        return HttpResponseBadRequest("Unknown action")
    src = source_for(request, request.POST.get("source", ""))
    if src is None:
        raise Http404("Not found")
    item_key = request.POST.get("item_key", "")
    reason = request.POST.get("reason", "").strip()[:REASON_MAX]
    source_key = _filter_key(request, request.POST.get("filter"))

    toast_type = "warning"
    item = _find_item(src, request, item_key)
    if item is None:
        text = ALREADY_DECIDED
    elif not (item.quick_approve if action == "approve" else item.quick_reject):
        text = OPEN_PAGE
    else:
        try:
            with transaction.atomic():
                text = src.decide(request, item_key, action, reason)
            toast_type = "success"
        except InboxDecisionError as exc:
            text = str(exc)

    if is_htmx(request):
        ctx = {**_list_context(request, source_key), "oob": True}
        response = render(request, "accounts/review_inbox/_list.html", ctx)
        return set_hx_headers(response, trigger={"toast": {"message": text, "type": toast_type}})
    flash = messages.success if toast_type == "success" else messages.warning
    flash(request, text)
    url = reverse("accounts:review_inbox", kwargs={"club_slug": club_slug})
    if source_key:
        url += f"?source={source_key}"
    return redirect(url)
