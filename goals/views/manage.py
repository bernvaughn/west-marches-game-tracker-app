"""Manage pages (slice S2): a GM creates, edits and closes goals."""

from django.contrib import messages
from django.db import transaction
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from accounts.permissions import admin_or_gm_required
from accounts.scoping import club_get_object_or_404
from goals.forms import GoalForm, ItemNeedFormSet, check_needs
from goals.models import ClubGoal
from goals.progress import goal_needs

LOCKED_NOTE = "Needs are locked after the first gift."
NOT_OPEN = "Only an open goal can be closed."


@admin_or_gm_required
@require_http_methods(["GET", "POST"])
def create(request, club_slug):
    return _form_view(request, None)


@admin_or_gm_required
@require_http_methods(["GET", "POST"])
def edit(request, club_slug, goal_id):
    goal = club_get_object_or_404(request, ClubGoal, pk=goal_id)
    return _form_view(request, goal)


def _form_view(request, goal):
    club = request.club
    instance = goal or ClubGoal(club=club, created_by=request.user)
    locked = goal is not None and goal.gifts.exists()
    data = request.POST if request.method == "POST" else None
    form = GoalForm(data, instance=instance, club=club, locked=locked)
    items = None
    if not locked:
        items = ItemNeedFormSet(data, instance=instance, prefix="item", form_kwargs={"club": club})
    if request.method == "POST":
        valid = form.is_valid()
        if items is not None:
            valid = items.is_valid() and valid
        if valid:
            check_needs(form, items)
            valid = not form.errors
        if valid:
            saved = _save(request, form, items, goal)
            messages.success(request, "Goal saved.")
            return redirect("goals:detail", club_slug=club.slug, goal_id=saved.pk)
    visible, more, more_open = _spare_split(items) if items is not None else ([], [], False)
    return render(
        request,
        "goals/form.html",
        {
            "form": form,
            "goal": goal,
            "locked": locked,
            "items": items,
            "items_visible": visible,
            "items_more": more,
            "items_more_open": more_open,
            "needs": goal_needs(goal) if locked else [],
            "error_summary": _error_summary(form, items),
        },
    )


def _save(request, form, items, goal):
    with transaction.atomic():
        if goal is not None:
            current = ClubGoal.objects.select_for_update().get(pk=goal.pk)
            if items is not None and current.gifts.exists():
                # A gift arrived while the GM edited: keep the needs as they are.
                items = None
                form.instance.coins_needed = current.coins_needed
                form.instance.points_needed = current.points_needed
                messages.warning(request, LOCKED_NOTE)
        if goal is not None:
            form.instance.is_starter = False
        saved = form.save()
        if items is not None:
            items.instance = saved
            items.save()
    return saved


def _spare_split(formset):
    """Split a formset's forms into (visible, more, more_open).

    The filled rows plus the first spare row stay visible. The other spare
    rows hide in a `<details>` block that opens when one is bound or has errors.
    """
    filled = [f for f in formset.forms if f.instance.pk]
    spares = [f for f in formset.forms if not f.instance.pk]
    more = spares[1:]
    more_open = any(f.is_bound and f.errors for f in more)
    return filled + spares[:1], more, more_open


def _error_summary(form, items):
    """Return [(message, anchor)] for every error, in page order."""
    entries = []
    for field in form:
        if field.errors:
            entries.append((f"{field.label}: {field.errors[0]}", f"#{field.id_for_label}"))
    if form.non_field_errors():
        entries.append((form.non_field_errors()[0], "#needs-section"))
    if items is not None:
        if items.non_form_errors():
            entries.append((items.non_form_errors()[0], "#needs-section"))
        for i, row in enumerate(items.forms):
            for field in row:
                if field.errors:
                    entries.append((f"Item {i + 1}: {field.errors[0]}", f"#item-{i}-row"))
    return entries


@admin_or_gm_required
@require_http_methods(["GET", "POST"])
def close(request, club_slug, goal_id):
    goal = club_get_object_or_404(request, ClubGoal, pk=goal_id)
    detail = redirect("goals:detail", club_slug=request.club.slug, goal_id=goal.pk)
    if goal.status != ClubGoal.Status.OPEN:
        messages.error(request, NOT_OPEN)
        return detail
    if request.method == "POST":
        closed = ClubGoal.objects.filter(pk=goal.pk, status=ClubGoal.Status.OPEN).update(
            status=ClubGoal.Status.CLOSED, closed_at=timezone.now()
        )
        if closed:
            messages.success(request, f"Closed {goal.name}.")
        else:
            messages.error(request, NOT_OPEN)
        return detail
    return render(request, "goals/close.html", {"goal": goal})
