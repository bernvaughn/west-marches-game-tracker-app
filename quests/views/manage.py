from datetime import date

from django.contrib import messages
from django.db import transaction
from django.db.models import Count
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from accounts.htmx import hx_response, is_htmx, render_modal_or_page
from accounts.permissions import can_see_gm_details, club_admin_required
from accounts.plan_limits import LimitReached, can_add, require_room
from accounts.scoping import club_get_object_or_404
from play_sessions.core import club_today
from quests.forms import QuestForm, RequirementFormSet, RewardFormSet, error_summary
from quests.models import Quest
from quests.notices import notify_new_quest


@club_admin_required
def quest_list(request, club_slug):
    today = club_today(request.club)
    quests = (
        Quest.objects.for_club(request.club)
        .annotate(completion_count=Count("completions"))
        .prefetch_related("rewards__item", "requirements__item")
    )
    rows = []
    for quest in quests:
        status = quest.status_on(today)
        if (
            status == "live"
            and quest.max_completions
            and quest.completion_count >= quest.max_completions
        ):
            status = "full"
        rows.append({"quest": quest, "status": status, "count": quest.completion_count})
    return render(
        request,
        "quests/manage/list.html",
        {"rows": rows, "can_see_gm": can_see_gm_details(request.user, request.club)},
    )


def _date_param(request):
    try:
        return date.fromisoformat(request.GET.get("date", ""))
    except ValueError:
        return None


def _form_view(request, quest):
    club = request.club
    today = club_today(club)
    was_live = quest is not None and quest.is_live_on(today)
    instance = quest or Quest(club=club)
    initial = {}
    if quest is None and (day := _date_param(request)):
        initial["start_date"] = day
    kwargs = {"instance": instance, "form_kwargs": {"club": club}}
    data = request.POST if request.method == "POST" else None
    form = QuestForm(data, instance=instance, club=club, initial=initial)
    reqs = RequirementFormSet(data, prefix="req", **kwargs)
    rews = RewardFormSet(data, prefix="rew", **kwargs)

    # Compute reward total: sum of item value * quantity for each
    # reward with an item. For stacked items, value_cp is for
    # value_units units, so per-unit value = value_cp / value_units.
    reward_total_cp = 0

    def _item_value_cp(item, quantity):
        if item.is_stacked and item.value_units:
            return (item.value_cp * quantity) // item.value_units
        return item.value_cp * quantity

    if request.method == "POST":
        # Use cleaned_data after validation
        for f in rews.forms:
            cd = getattr(f, "cleaned_data", None)
            if cd and not cd.get("DELETE"):
                item = cd.get("item")
                quantity = cd.get("quantity") or 0
                if item:
                    reward_total_cp += _item_value_cp(item, quantity)
    else:
        # GET request: compute from existing instance
        if quest:
            for reward in quest.rewards.all():
                if reward.item:
                    reward_total_cp += _item_value_cp(reward.item, reward.quantity)

    limit_message = None
    if quest is None and request.method != "POST" and not (check := can_add(club, "town")).ok:
        limit_message = check.message
    if request.method == "POST":
        valid = [form.is_valid(), reqs.is_valid(), rews.is_valid()]
        if all(valid):
            try:
                with transaction.atomic():
                    if quest is None:
                        require_room(club, "town")
                    form.instance.is_starter = False
                    saved = form.save()
                    reqs.instance = saved
                    rews.instance = saved
                    reqs.save()
                    rews.save()
                    if not was_live and saved.is_live_on(today):
                        notify_new_quest(saved, exclude_user=request.user)
            except LimitReached as exc:
                limit_message = exc.message
            else:
                messages.success(request, f"Saved quest {saved.name}.")
                if is_htmx(request):
                    return hx_response(trigger={"appModalClose": True, "agendaChanged": True})
                return redirect("quests:manage", club_slug=club.slug)
    reqs_visible, reqs_more, reqs_more_open = _spare_split(reqs)
    rews_visible, rews_more, rews_more_open = _spare_split(rews)
    return render_modal_or_page(
        request,
        "quests/manage/_form_modal.html",
        "quests/manage/form.html",
        {
            "form": form,
            "reqs": reqs,
            "rews": rews,
            "reqs_visible": reqs_visible,
            "reqs_more": reqs_more,
            "reqs_more_open": reqs_more_open,
            "rews_visible": rews_visible,
            "rews_more": rews_more,
            "rews_more_open": rews_more_open,
            "quest": quest,
            "limit_message": limit_message,
            "reward_total_cp": reward_total_cp,
            "error_summary": error_summary(form, reqs, rews),
        },
    )


def _spare_split(formset):
    """Split a formset's forms into (visible, more, more_open).

    The filled rows plus the first spare row stay visible. The remaining
    spare rows hide in a `<details>` block that opens when one of them is
    bound or has errors. The fields still submit while the block is closed.
    """
    filled = [f for f in formset.forms if f.instance.pk]
    spares = [f for f in formset.forms if not f.instance.pk]
    visible = filled + spares[:1]
    more = spares[1:]
    more_open = any(f.is_bound or f.errors for f in more)
    return visible, more, more_open


@club_admin_required
def quest_create(request, club_slug):
    return _form_view(request, None)


@club_admin_required
def quest_edit(request, club_slug, pk):
    return _form_view(request, club_get_object_or_404(request, Quest, pk=pk))


@club_admin_required
@require_POST
def quest_delete(request, club_slug, pk):
    quest = club_get_object_or_404(request, Quest, pk=pk)
    if quest.completions.exists():
        messages.error(request, f"{quest.name} has completions. Set an end date instead.")
    else:
        quest.delete()
        messages.success(request, f"Deleted quest {quest.name}.")
    return redirect("quests:manage", club_slug=request.club.slug)
