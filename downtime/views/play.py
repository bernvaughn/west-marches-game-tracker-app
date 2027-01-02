"""Downtime play views: list live actions, spend points, show the result."""

from django.contrib import messages
from django.db.models import Exists, OuterRef, Q, Sum
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import path, reverse
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.http import require_POST

from accounts.features import feature_enabled
from accounts.htmx import htmx_or_redirect, is_htmx, render_modal_or_page, set_hx_headers
from accounts.mixins import (
    CharacterContextMixin,
    ClubContextMixin,
    ClubScopedMixin,
    PermissionMixin,
)
from accounts.permissions import club_member_required, is_club_admin, is_game_master
from accounts.plan_limits import plan_allows
from core.redirects import safe_next_url
from core.whats_new import badge, opened_on, since_day
from downtime import saving, services
from downtime.adventure.awards import action_awards, load_entries, load_trees
from downtime.adventure.gates import held_tag_ids, tag_item_phrase
from downtime.models import AdventureRun, DowntimeAction, DowntimeResult
from downtime.views.adventure import ContinueAdventureView, StartAdventureView
from downtime.wheel import wheel_payload
from ledger import services as ledger_services
from ledger.services import item_quantities
from play_sessions.core import club_today
from player_characters import life
from player_characters.access import owns_character

FOLD_MAX_ACTIONS = 6
COST_CHOICES = ("1", "2", "3+")
TYPE_CHOICES = ("adventure", "simple")
AVAILABILITY_CHOICES = ("now", "upcoming")


def _live_q(today):
    """Q matching actions available on `date` (open start/end allowed)."""
    return Q(
        Q(start_date__isnull=True) | Q(start_date__lte=today),
        Q(end_date__isnull=True) | Q(end_date__gte=today),
        held_by_goal=False,
    )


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
            name = tag_item_phrase(choice.gate_tag.name)
        else:
            continue
        if name not in names:
            names.append(name)
    return names


def _spin_again(request, res, owner, balance):
    """The paid repeat of this action as {"cost", "url"}, or None if it cannot be paid now."""
    from player_characters.selection import selected_character

    action = res.action
    character = res.character
    if not owner or not life.can_act(character):
        return None
    chosen = selected_character(request)
    if chosen is None or chosen.pk != character.pk:
        return None
    if not action.is_live_on(club_today(request.club)):
        return None
    if not action.plain_entries().exists() or balance < action.cost:
        return None
    if services.starts_left_this_week(character, action) == 0:
        return None
    return {
        "cost": action.cost,
        "url": reverse("downtime:spend", args=[request.club.slug, action.pk]),
    }


def _result_context(request, res, spin=False, full_page=False):
    from accounts.dashboard_ready import affordable_downtime_actions

    entry = res.entry
    items = list(entry.items.select_related("item")) if entry else []
    membership = getattr(request, "membership", None)
    owner = membership is not None and res.character.owner_id == membership.pk
    next_job_ready = (
        owner
        and life.can_act(res.character)
        and bool(affordable_downtime_actions(request.club, res.character))
    )
    balance = services.balance(res.character)
    spin_again = _spin_again(request, res, owner, balance)
    earn_hint = None
    if owner and not spin_again and life.can_act(res.character):
        earn_hint = _earn_hint(request, res.character)
    coin_before = coin_after = None
    if res.ledger_entry_id:
        from ledger.models import LedgerLine

        lines = LedgerLine.objects.filter(entry__character=res.character)
        coin_after = (
            lines.filter(entry_id__lte=res.ledger_entry_id).aggregate(t=Sum("coins"))["t"] or 0
        )
        gained = (
            LedgerLine.objects.filter(entry_id=res.ledger_entry_id).aggregate(t=Sum("coins"))["t"]
            or 0
        )
        coin_before = coin_after - gained
    return {
        "coin_before": coin_before,
        "coin_after": coin_after,
        "next_job": not spin and next_job_ready,
        "next_job_ready": next_job_ready,
        "result": res,
        "entry": entry,
        "items": items,
        "wheel": wheel_payload(res) if spin else None,
        "spin": spin,
        "full_page": full_page,
        "used_not_spent": _used_not_spent(res),
        "balance": balance,
        "spin_again": spin_again,
        "earn_hint": earn_hint,
        "coin_balance": ledger_services.coin_balance(res.character),
    }


def _result_response(request, res, spin=False):
    return render_modal_or_page(
        request,
        "downtime/play/_result_modal.html",
        "downtime/play/result.html",
        _result_context(request, res, spin, full_page=not is_htmx(request)),
    )


def _back_to_play(request):
    url = safe_next_url(request, request.POST.get("next")) or reverse(
        "downtime:play", args=[request.club.slug]
    )
    return htmx_or_redirect(request, url)


def _earn_hint(request, character):
    """Say how to earn points: the RSVP award and the first payable session, or None."""
    from play_sessions.models import PlayerRSVP
    from play_sessions.rsvp_awards import payable_sessions, rsvp_points_for

    club = request.club
    if character is None or request.membership is None:
        return None
    if not feature_enabled(club, "sessions") or not feature_enabled(club, "downtime"):
        return None
    points = rsvp_points_for(club)
    if points <= 0:
        return None
    session = (
        payable_sessions(club, timezone.now())
        .annotate(
            answered=Exists(
                PlayerRSVP.objects.filter(session=OuterRef("pk"), member=request.membership)
            )
        )
        .order_by("starts_at", "pk")
        .first()
    )
    if session is None:
        return {"points": points, "session": None}
    if session.answered:
        return None
    return {"points": points, "session": session}


def _can_request_points(request, character):
    return bool(
        character is not None
        and owns_character(request.user, character)
        and not (
            is_club_admin(request.user, request.club) or is_game_master(request.user, request.club)
        )
    )


def _build_cards(request, character, balance, actions, today):
    """Build the card dicts that `_jobs.html` shows for `actions`."""
    entries_by_outcome = load_entries(actions) if actions else {}
    tree = holdings = tag_ids = None
    if character and any(a.is_adventure for a in actions):
        holdings = item_quantities(character)
        tree = load_trees(actions, entries_by_outcome)
        tag_ids = held_tag_ids(holdings) if tree.has_tag_gate else None
    block_reason = life.act_block_reason(character)
    week_counts = services.starts_this_week(character, actions) if character else {}
    continuing = set()
    if character and week_counts:
        continuing = set(
            AdventureRun.objects.filter(
                character=character,
                result_id=None,
                action_id__in=[a.pk for a in actions if a.pk in week_counts],
            ).values_list("action_id", flat=True)
        )

    club = request.club
    membership = getattr(request, "membership", None)
    since = since_day(membership, club)
    goal = saving.current_goal(character) if character else None
    adventures_ok = plan_allows(club, "adventures")
    cards = []
    for action in actions:
        status = action.status_on(today)
        is_live = status == "live"
        is_adventure = action.is_adventure
        has_plain = action.has_plain_entry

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
                awards_summary = action_awards(
                    action, character, holdings=holdings, tree=tree, held_tag_ids=tag_ids
                )
            else:
                awards_summary = None
        else:
            # Should not happen, but fallback
            rewards = []
            awards_summary = None

        # Determine reason for not being able to take the action
        reason = block_reason
        left = None
        if action.pk in week_counts:
            left = max(action.per_week_limit - week_counts[action.pk], 0)
        done = left == 0
        if not reason and done:
            reason = "Done this week."
        if not reason and balance is not None and balance < action.cost:
            reason = "Not enough downtime points."
        cards.append(
            {
                "action": action,
                "rewards": rewards,
                "reason": reason,
                "left_this_week": left,
                "done_this_week": done,
                "continuing": action.pk in continuing,
                "awards_summary": awards_summary,
                "is_adventure": is_adventure,
                "has_plain": has_plain,
                "is_live": is_live,
                "status": status,
                "starts_on": action.start_date if status == "upcoming" else None,
                "detail_url": reverse("downtime:action", args=[club.slug, action.pk]),
                "saving": goal is not None and goal.action_id == action.pk,
                "can_save": bool(
                    character
                    and not block_reason
                    and is_live
                    and (has_plain or (is_adventure and adventures_ok))
                ),
                "whats_new_badge": (
                    badge(opened_on(action, club), action.end_date, since, today)
                    if is_live
                    else None
                ),
                "find_in_town_url": reverse("shops:index", args=[request.club.slug])
                + f"#town-downtime-{action.pk}",
            }
        )
    return cards


@method_decorator(club_member_required, name="dispatch")
class PlayView(ClubScopedMixin, CharacterContextMixin, ClubContextMixin, View):
    def get(self, request, club_slug):
        today = club_today(request.club)
        character = self.get_selected_character()
        char_ctx = self.get_character_context(character)
        balance = char_ctx["downtime_balance"] if character else None

        costs = request.GET.getlist("cost")
        types = [t for t in request.GET.getlist("type") if t in TYPE_CHOICES]
        avails = request.GET.getlist("availability")

        # Actions with plain entries OR an adventure (root prompt), in one query.
        qs = self.get_club_queryset(DowntimeAction).with_play_flags()
        qs = qs.filter(Q(has_plain_entry=True) | Q(has_root_prompt=True))

        if avails:
            cond = Q()
            if "now" in avails:
                cond |= _live_q(today)
            if "upcoming" in avails:
                cond |= Q(start_date__gt=today, held_by_goal=False)
            qs = qs.filter(cond)
        elif character:
            # Live actions, plus actions where this character has an unfinished run.
            unfinished = AdventureRun.objects.filter(
                action=OuterRef("pk"), character=character, result_id=None
            )
            qs = qs.filter(_live_q(today) | Q(Exists(unfinished)))
        else:
            qs = qs.live_on(today)

        if costs:
            cond = Q()
            if "1" in costs:
                cond |= Q(cost=1)
            if "2" in costs:
                cond |= Q(cost=2)
            if "3+" in costs:
                cond |= Q(cost__gte=3)
            qs = qs.filter(cond)

        # Actions with plain entries come first, then adventure-only actions.
        sort_cost = request.GET.get("sort") == "cost"
        if sort_cost:
            actions = list(qs.order_by("-cost", "name", "pk"))
        else:
            listed = list(qs)
            actions = [a for a in listed if a.has_plain_entry] + [
                a for a in listed if not a.has_plain_entry
            ]

        # Both or neither type ticked shows everything.
        if len(set(types)) == 1:
            want_adventure = types[0] == "adventure"
            actions = [a for a in actions if a.is_adventure == want_adventure]

        cards = _build_cards(request, character, balance, actions, today)
        ctx = {
            "cards": cards,
            "character": character,
            "balance": balance,
            "cost_1": "1" in costs,
            "cost_2": "2" in costs,
            "cost_3plus": "3+" in costs,
            "type_adventure": "adventure" in types,
            "type_simple": "simple" in types,
            "avail_now": "now" in avails,
            "avail_upcoming": "upcoming" in avails,
            "has_filters": bool(costs or types or avails),
            "sort_cost": sort_cost,
            "filters_fold": not (costs or types or avails or sort_cost)
            and len(cards) <= FOLD_MAX_ACTIONS,
            "is_htmx": is_htmx(request),
            "adventures_allowed": plan_allows(request.club, "adventures"),
            "earn_hint": None if is_htmx(request) else _earn_hint(request, character),
            "can_request_points": _can_request_points(request, character),
        }
        return render_modal_or_page(
            request,
            "downtime/play/_jobs.html",
            "downtime/play/index.html",
            ctx,
        )


@method_decorator(club_member_required, name="dispatch")
class ActionView(ClubScopedMixin, CharacterContextMixin, ClubContextMixin, View):
    """One downtime action: the same card as the list, on its own page."""

    def get(self, request, club_slug, pk):
        today = club_today(request.club)
        action = get_object_or_404(self.get_club_queryset(DowntimeAction).with_play_flags(), pk=pk)
        staff = is_club_admin(request.user, request.club) or is_game_master(
            request.user, request.club
        )
        character = self.get_selected_character()
        status = action.status_on(today)
        has_rewards = action.has_plain_entry or action.has_root_prompt
        if not staff and not self._player_may_see(action, character, status, has_rewards):
            raise Http404
        char_ctx = self.get_character_context(character)
        balance = char_ctx["downtime_balance"] if character else None
        card = _build_cards(request, character, balance, [action], today)[0]
        if staff and status == "ended":
            card["staff_note"] = "Ended"
        elif staff and status == "held":
            card["staff_note"] = "Waits for a club goal"
        list_url = reverse("downtime:play", args=[club_slug])
        back_url = reverse("shops:index", args=[club_slug])
        if status == "live":
            back_url += f"#town-downtime-{action.pk}"
        secondary = [{"url": list_url, "label": "All downtime actions"}]
        if is_club_admin(request.user, request.club):
            secondary.append(
                {
                    "url": reverse("downtime:action_edit", args=[club_slug, action.pk]),
                    "label": "Edit action",
                }
            )
        ctx = {
            "action": action,
            "cards": [card],
            "single": True,
            "character": character,
            "balance": balance,
            "back_url": back_url,
            "secondary": secondary,
            "is_htmx": is_htmx(request),
            "adventures_allowed": plan_allows(request.club, "adventures"),
            "earn_hint": None if is_htmx(request) else _earn_hint(request, character),
            "can_request_points": _can_request_points(request, character),
        }
        return render_modal_or_page(
            request,
            "downtime/play/_jobs.html",
            "downtime/play/action.html",
            ctx,
        )

    @staticmethod
    def _player_may_see(action, character, status, has_rewards):
        """Match the list: live or upcoming with rewards, or an unfinished run here."""
        if (
            character is not None
            and AdventureRun.objects.filter(
                action=action, character=character, result_id=None
            ).exists()
        ):
            return True
        return status in ("live", "upcoming") and has_rewards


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
            result = services.spend(character, action, request.user, today=club_today(request.club))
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
                request,
                "downtime/play/_result_body.html",
                _result_context(request, res, spin=False),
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
    path("action/<int:pk>/", ActionView.as_view(), name="action"),
    path("spend/<int:pk>/", SpendView.as_view(), name="spend"),
    path("result/<int:pk>/", ResultView.as_view(), name="result"),
    path("result/<int:pk>/replay/", ReplayView.as_view(), name="replay"),
    path("adventure/start/<int:pk>/", StartAdventureView.as_view(), name="adventure_start"),
    path(
        "adventure/continue/<int:pk>/", ContinueAdventureView.as_view(), name="adventure_continue"
    ),
]
