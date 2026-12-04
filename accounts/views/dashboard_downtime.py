"""Downtime spend views for dashboard: HTMX partial endpoints for wheel modal."""

from django.contrib import messages
from django.http import Http404
from django.shortcuts import redirect
from django.utils import timezone

from accounts.htmx import is_htmx, set_hx_headers
from accounts.views.dashboard_base import DashboardHTMXView
from downtime import services
from downtime.models import DowntimeAction
from downtime.views.play import _back_to_play, _result_context


class DowntimeSpendView(DashboardHTMXView):
    """
    HTMX partial endpoint for downtime spend from dashboard.
    GET (htmx): Returns a confirm modal for the action.
    GET (no htmx): Redirects to the Downtime page.
    POST: Spends points and returns result modal with toast and `downtimeSpent` trigger.
    """

    http_method_names = ["get", "post"]

    def dispatch(self, request, *args, **kwargs):
        self.club = request.club
        self.character = self.get_character_or_404(request)
        self.action = self.get_club_object_or_404(request, DowntimeAction, pk=kwargs["action_pk"])

        # Check if action is live
        today = timezone.localdate()
        if not self.action.is_live_on(today):
            raise Http404("Action not available today.")

        # Check if character can afford this action
        balance = services.balance(self.character)
        if balance < self.action.cost:
            raise Http404("Not enough downtime points.")
        # Check eligibility rules
        rule_reason = services.rule_block_reason(self.character, self.action, today)
        if rule_reason:
            raise Http404(rule_reason)

        self.balance = balance
        return super().dispatch(request, *args, **kwargs)

    def get(self, request, club_slug, action_pk):
        # Non-HTMX GET: redirect to the downtime play page where the player can spend the point
        if not is_htmx(request):
            return redirect("downtime:play", club_slug=self.club.slug)

        # HTMX GET: return a confirm modal. The POST above spins the wheel and spends the point.
        entries = list(self.action.entries.prefetch_related("items__item"))
        if not entries:
            raise Http404("Action has no rewards.")
        rewards = [
            {"entry": e, "percent": p, "items": list(e.items.all())}
            for e, p in services.chances(entries)
        ]
        ctx = {
            "club": self.club,
            "action": self.action,
            "character": self.character,
            "balance": self.balance,
            "rewards": rewards,
            "spend_url": request.path,
        }
        return self.htmx_modal_response(
            request, "accounts/_dashboard_downtime_confirm_modal.html", ctx
        )

    def post(self, request, club_slug, action_pk):
        # Spend the points
        try:
            result = services.spend(self.character, self.action, request.user)
        except services.DowntimeError as exc:
            messages.error(request, str(exc))
            return _back_to_play(request)

        if is_htmx(request):
            # Build result context with wheel
            ctx = _result_context(result, spin=True)
            # Add club to context for URL generation in template
            ctx["club"] = self.club
            response = self.htmx_modal_response(
                request, "accounts/_dashboard_downtime_result_modal.html", ctx
            )
            # Emit toast with result summary
            entry = result.entry
            if entry:
                toast_msg = entry.label
                if entry.coins:
                    toast_msg += f" + {entry.coins} cp"
                for ei in entry.items.all():
                    toast_msg += f", {ei.quantity}×{ei.item.name}"
            else:
                toast_msg = "No reward this time."
            set_hx_headers(
                response,
                trigger={
                    "toast": {"message": toast_msg, "type": "success"},
                    "downtimeSpent": True,
                },
            )
            return response
        return redirect("downtime:result", club_slug=self.club.slug, pk=result.pk)
