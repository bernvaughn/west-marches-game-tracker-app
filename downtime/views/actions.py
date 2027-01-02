"""Downtime actions: club admin pages."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import cast

from django.contrib import messages
from django.db import transaction
from django.db.models import Count, IntegerField, OuterRef, Q, Subquery
from django.db.models.functions import Coalesce
from django.shortcuts import redirect, render
from django.urls import path

from accounts.permissions import club_admin_required
from accounts.plan_limits import LimitReached, can_add, plan_allows, require_room
from accounts.scoping import club_get_object_or_404
from downtime.forms import BaseEntryFormSet, DowntimeActionForm, EntryFormSet
from downtime.models import AdventureOutcome, DowntimeAction
from downtime.views.adventure_builder import adventure_builder
from play_sessions.core import club_today


@club_admin_required
def actions(request, club_slug):
    today = club_today(request.club)
    outcomes = (
        AdventureOutcome.objects.filter(action=OuterRef("pk"))
        .order_by()
        .values("action")
        .annotate(n=Count("pk"))
        .values("n")
    )
    queryset = (
        DowntimeAction.objects.filter(club=request.club)
        .with_play_flags()
        .annotate(
            entry_count=Count("entries", filter=Q(entries__outcome__isnull=True)),
            outcome_count=Coalesce(Subquery(outcomes, output_field=IntegerField()), 0),
        )
    )
    rows = []
    for a in queryset:
        status = a.status_on(today)
        rows.append(
            {
                "action": a,
                "status": status,
                "count": a.entry_count,
                "is_adventure": a.is_adventure,
                "outcomes": a.outcome_count,
                "hidden": status == "live" and not a.is_adventure and a.entry_count == 0,
            }
        )
    return render(request, "downtime/manage/list.html", {"rows": rows})


@dataclass(frozen=True)
class GoalHold:
    """A downtime action made for a club goal: held from its first save."""

    goal_name: str
    return_url: str
    after_save: Callable[[DowntimeAction], object]


def _form_view(request, action, goal_hold=None):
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
            if goal_hold is not None:
                form.instance.held_by_goal = True
            saved = form.save()
            if entries is not None:
                entries.instance = saved
                entries.save()
            if goal_hold is None:
                messages.success(request, f"Saved downtime action {saved.name}.")
                return redirect("downtime:actions", club_slug=club.slug)
            goal_hold.after_save(saved)
            messages.success(
                request,
                f"Saved downtime action {saved.name}. Players see it when the goal finishes.",
            )
            return redirect(goal_hold.return_url)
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
            "goal_hold": goal_hold,
        },
    )


@club_admin_required
def action_new(request, club_slug):
    if request.method == "POST":
        with transaction.atomic():
            return _form_view(request, None)
    return _form_view(request, None)


def new_action_for_goal(request, goal_hold):
    """The new-action form for a goal. The caller checks who may use it."""
    if request.method == "POST":
        with transaction.atomic():
            return _form_view(request, None, goal_hold=goal_hold)
    return _form_view(request, None, goal_hold=goal_hold)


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
