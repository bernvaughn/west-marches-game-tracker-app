"""Downtime play views: list live actions, spend points, show the result."""

from django.contrib import messages
from django.db.models import Q
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import path, reverse
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.http import require_POST

from accounts.htmx import htmx_or_redirect, is_htmx, render_modal_or_page, set_hx_headers
from accounts.mixins import (
    CharacterContextMixin,
    ClubContextMixin,
    ClubScopedMixin,
    PermissionMixin,
)
from accounts.permissions import club_member_required
from accounts.plan_limits import plan_allows
from downtime import services
from downtime.models import AdventureRun, DowntimeAction, DowntimeResult
from downtime.views.adventure import ContinueAdventureView, StartAdventureView
from downtime.wheel import wheel_payload
from ledger import services as ledger_services
from player_characters import life

COST_CHOICES = ("1", "2", "3+")
REWARD_CHOICES = ("coins", "items", "mixed")
AVAILABILITY_CHOICES = ("now", "upcoming")


def _live_q(today):
    """Q matching actions available on `date` (open start/end allowed)."""
    return Q(
        Q(start_date__isnull=True) | Q(start_date__lte=today),
        Q(end_date__isnull=True) | Q(end_date__gte=today),
    )


def _reward_type(action):
    """Reward type of an action from its entries: coins, items, or mixed.

    Coins: outcomes can include coins but never items. Items: outcomes can
    include items but never coins. Mixed: outcomes can include both (across
    entries), or neither.
    Entries are expected to be prefetched by the caller.
    """
    can_coins = any(entry.coins > 0 for entry in action.plain_rows())
    can_items = any(entry.items.exists() for entry in action.plain_rows())
    if can_coins and can_items:
        return "mixed"
    if can_coins:
        return "coins"
    if can_items:
        return "items"
    return "mixed"


def _get_awards_summary(action, character, *, holdings=None):
    from downtime.adventure.awards import action_awards

    return action_awards(action, character, holdings=holdings)


def _used_not_spent(res):
    """Names of items an adventure path needed but did not use up (item and tag gates)."""
    from downtime.models import AdventureRun

    run = AdventureRun.objects.filter(result=res).first()
    if run is None:
        return []
    names = []
    steps = run.steps.select_related("choice__gate_item", "choice__gate_tag")
    for step in steps:
        choice = step.choice
        if choice is None:
            continue
        if choice.gate_kind == "item" and choice.gate_item:
            name = choice.gate_item.name
        elif choice.gate_kind == "tag" and choice.gate_tag:
            name = f"an item tagged {choice.gate_tag.name}"
        else:
            continue
        if name not in names:
            names.append(name)
    return names


def _result_context(res, spin=False, full_page=False):
    entry = res.entry
    items = list(entry.items.select_related("item")) if entry else []
    return {
        "result": res,
        "entry": entry,
        "items": items,
        "wheel": wheel_payload(res) if spin else None,
        "spin": spin,
        "full_page": full_page,
        "used_not_spent": _used_not_spent(res),
        "balance": services.balance(res.character),
        "coin_balance": ledger_services.coin_balance(res.character),
    }


def _result_response(request, res, spin=False):
    return render_modal_or_page(
        request,
        "downtime/play/_result_modal.html",
        "downtime/play/result.html",
        _result_context(res, spin, full_page=not is_htmx(request)),
    )


def _back_to_play(request):
    url = reverse("downtime:play", args=[request.club.slug])
    return htmx_or_redirect(request, url)


@method_decorator(club_member_required, name="dispatch")
class PlayView(ClubScopedMixin, CharacterContextMixin, ClubContextMixin, View):
    def get(self, request, club_slug):
        today = timezone.localdate()
        character = self.get_selected_character()
        char_ctx = self.get_character_context(character)
        balance = char_ctx["downtime_balance"] if character else None

        costs = request.GET.getlist("cost")
        reward_types = request.GET.getlist("reward")
        avails = request.GET.getlist("availability")

        # Get actions with plain entries OR adventure (root prompt)
        plain_qs = self.get_club_queryset(DowntimeAction).with_plain_entries().prefetch_plain()
        adventure_qs = (
            self.get_club_queryset(DowntimeAction).filter(prompts__is_root=True).distinct()
        )

        # If the character has unfinished runs for ended actions, include those actions
        unfinished_action_pks = set()
        if character:
            unfinished_runs = AdventureRun.objects.filter(
                character=character, result_id=None
            ).values_list("action_id", flat=True)
            unfinished_action_pks = set(unfinished_runs)

        if avails:
            cond = Q()
            if "now" in avails:
                cond |= _live_q(today)
            if "upcoming" in avails:
                cond |= Q(start_date__gt=today)
            plain_qs = plain_qs.filter(cond)
            adventure_qs = adventure_qs.filter(cond)
        else:
            # No availability chip: keep the current behavior (live actions only),
            # but also include actions with unfinished runs for this character.
            if unfinished_action_pks:
                # Include live actions OR actions with unfinished runs
                live_or_unfinished = _live_q(today) | Q(pk__in=unfinished_action_pks)
                plain_qs = plain_qs.filter(live_or_unfinished)
                adventure_qs = adventure_qs.filter(live_or_unfinished)
            else:
                plain_qs = plain_qs.live_on(today)
                adventure_qs = adventure_qs.live_on(today)

        if costs:
            cond = Q()
            if "1" in costs:
                cond |= Q(cost=1)
            if "2" in costs:
                cond |= Q(cost=2)
            if "3+" in costs:
                cond |= Q(cost__gte=3)
            plain_qs = plain_qs.filter(cond)
            adventure_qs = adventure_qs.filter(cond)

        if reward_types:
            # Reward type filter only applies to plain actions
            plain_actions = list(plain_qs)
            filtered_plain = []
            for action in plain_actions:
                rtype = _reward_type(action)
                if rtype in reward_types:
                    filtered_plain.append(action)
            plain_qs = filtered_plain
        else:
            plain_actions = list(plain_qs)
            filtered_plain = plain_actions

        adventure_actions = list(adventure_qs)

        # Combine, avoiding duplicates (action with both plain entries and adventure)
        seen = set()
        actions = []
        for action in filtered_plain + adventure_actions:
            if action.pk not in seen:
                seen.add(action.pk)
                actions.append(action)

        cards = []
        for action in actions:
            is_adventure = action.is_adventure
            has_plain = action.plain_entries().exists()

            if has_plain and not is_adventure:
                # Pure plain action - show D10 table
                rewards = [
                    {"entry": e, "percent": p, "items": list(e.items.all())}
                    for e, p in services.chances(action.plain_rows())
                ]
                awards_summary = None
            elif is_adventure:
                # Adventure action - show awards summary, no D10 table
                rewards = []
                if character:
                    from ledger.services import item_quantities

                    holdings = item_quantities(character)
                    awards_summary = _get_awards_summary(action, character, holdings=holdings)
                else:
                    awards_summary = None
            else:
                # Should not happen, but fallback
                rewards = []
                awards_summary = None

            # Determine reason for not being able to take the action
            reason = life.act_block_reason(character)
            if not reason and balance is not None and balance < action.cost:
                reason = "Not enough downtime points."
            cards.append(
                {
                    "action": action,
                    "rewards": rewards,
                    "reason": reason,
                    "awards_summary": awards_summary,
                    "is_adventure": is_adventure,
                    "has_plain": has_plain,
                    "is_live": action.is_live_on(today),
                    "find_in_town_url": reverse("shops:index", args=[request.club.slug])
                    + f"#town-downtime-{action.pk}",
                }
            )
        ctx = {
            "cards": cards,
            "character": character,
            "balance": balance,
            "cost_1": "1" in costs,
            "cost_2": "2" in costs,
            "cost_3plus": "3+" in costs,
            "reward_coins": "coins" in reward_types,
            "reward_items": "items" in reward_types,
            "reward_mixed": "mixed" in reward_types,
            "avail_now": "now" in avails,
            "avail_upcoming": "upcoming" in avails,
            "has_filters": bool(costs or reward_types or avails),
            "is_htmx": is_htmx(request),
            "adventures_allowed": plan_allows(request.club, "adventures"),
        }
        return render_modal_or_page(
            request,
            "downtime/play/_jobs.html",
            "downtime/play/index.html",
            ctx,
        )


@method_decorator(club_member_required, name="dispatch")
@method_decorator(require_POST, name="dispatch")
class SpendView(ClubScopedMixin, CharacterContextMixin, ClubContextMixin, View):
    def post(self, request, club_slug, pk):
        action = self.get_club_object_or_404(DowntimeAction, pk=pk)
        character = self.get_selected_character()
        if character is None:
            messages.error(request, "You have no character to spend points for.")
            return _back_to_play(request)
        try:
            result = services.spend(character, action, request.user)
        except services.DowntimeError as exc:
            messages.error(request, str(exc))
            return _back_to_play(request)
        if is_htmx(request):
            response = _result_response(request, result, spin=True)
            set_hx_headers(response, trigger="downtimeSpent")
            return response
        return redirect("downtime:result", club_slug=self.club.slug, pk=result.pk)


@method_decorator(club_member_required, name="dispatch")
class ResultView(ClubScopedMixin, PermissionMixin, View):
    def get(self, request, club_slug, pk):
        res = self.get_club_object_or_404(DowntimeResult, pk=pk)
        if not self.can_view_inventory(request.user, res.character):
            raise Http404
        if is_htmx(request) and request.GET.get("fragment") == "body":
            # Spin completion fetches this URL and swaps in only the result panel.
            return render(
                request, "downtime/play/_result_body.html", _result_context(res, spin=False)
            )
        return _result_response(request, res, spin=request.GET.get("spin") == "1")


@method_decorator(club_member_required, name="dispatch")
class ReplayView(ClubScopedMixin, PermissionMixin, View):
    """Re-render the result modal with spin=True so the wheel re-runs the same result."""

    def get(self, request, club_slug, pk):
        res = self.get_club_object_or_404(DowntimeResult, pk=pk)
        if not self.can_view_inventory(request.user, res.character):
            raise Http404
        return _result_response(request, res, spin=True)


play_urls = [
    path("", PlayView.as_view(), name="play"),
    path("spend/<int:pk>/", SpendView.as_view(), name="spend"),
    path("result/<int:pk>/", ResultView.as_view(), name="result"),
    path("result/<int:pk>/replay/", ReplayView.as_view(), name="replay"),
    path("adventure/start/<int:pk>/", StartAdventureView.as_view(), name="adventure_start"),
    path(
        "adventure/continue/<int:pk>/", ContinueAdventureView.as_view(), name="adventure_continue"
    ),
]
