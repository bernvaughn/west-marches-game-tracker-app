"""Downtime actions: club admin pages."""

from typing import cast

from django.contrib import messages
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import redirect, render
from django.urls import path
from django.utils import timezone

from accounts.permissions import club_admin_required
from accounts.plan_limits import LimitReached, can_add, plan_allows, require_room
from accounts.scoping import club_get_object_or_404
from downtime.forms import BaseEntryFormSet, DowntimeActionForm, EntryFormSet
from downtime.models import DowntimeAction
from downtime.views.adventure_builder import adventure_builder


@club_admin_required
def actions(request, club_slug):
    today = timezone.localdate()
    rows = [
        {"action": a, "status": a.status_on(today), "count": a.entry_count}
        for a in DowntimeAction.objects.filter(club=request.club).annotate(
            entry_count=Count("entries", filter=Q(entries__outcome__isnull=True))
        )
    ]
    return render(request, "downtime/manage/list.html", {"rows": rows})


def _form_view(request, action):
    club = request.club
    instance = action or DowntimeAction(club=club)
    data = request.POST if request.method == "POST" else None
    form = DowntimeActionForm(data, instance=instance, club=club)
    is_adventure = bool(action and action.is_adventure)
    entries = (
        None
        if is_adventure
        else cast(
            BaseEntryFormSet, EntryFormSet(data, instance=instance, prefix="entries", club=club)
        )
    )
    limit_message = None
    if action is None and request.method != "POST" and not (check := can_add(club, "town")).ok:
        limit_message = check.message
    if request.method == "POST":
        valid = [form.is_valid(), entries is None or entries.is_valid()]
        if is_adventure and any(key.startswith("entries-") for key in request.POST):
            form.add_error(None, "Use the adventure builder to edit this action's rewards.")
            valid.append(False)
        if all(valid) and action is None:
            try:
                require_room(club, "town")
            except LimitReached as exc:
                limit_message = exc.message
                valid.append(False)
        if all(valid):
            form.instance.is_starter = False
            saved = form.save()
            if entries is not None:
                entries.instance = saved
                entries.save()
            messages.success(request, f"Saved downtime action {saved.name}.")
            return redirect("downtime:actions", club_slug=club.slug)
    if entries is not None:
        entries.live_chances()
    return render(
        request,
        "downtime/manage/form.html",
        {
            "form": form,
            "entries": entries,
            "action": action,
            "is_adventure": is_adventure,
            "adventures_allowed": plan_allows(club, "adventures"),
            "limit_message": limit_message,
        },
    )


@club_admin_required
def action_new(request, club_slug):
    if request.method == "POST":
        with transaction.atomic():
            return _form_view(request, None)
    return _form_view(request, None)


@club_admin_required
def action_edit(request, club_slug, pk):
    if request.method == "POST":
        with transaction.atomic():
            action = club_get_object_or_404(request, DowntimeAction, pk=pk)
            action = DowntimeAction.objects.select_for_update().get(pk=action.pk)
            return _form_view(request, action)
    return _form_view(request, club_get_object_or_404(request, DowntimeAction, pk=pk))


actions_urls = [
    path("manage/", actions, name="actions"),
    path("manage/new/", action_new, name="action_new"),
    path("manage/<int:pk>/", action_edit, name="action_edit"),
    path("manage/<int:pk>/adventure/", adventure_builder, name="adventure_builder"),
]
