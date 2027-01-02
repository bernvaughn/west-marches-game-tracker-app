"""Dashboard quest turn-in HTMX endpoint."""

from django.http import Http404

from accounts.views.dashboard_base import DashboardHTMXView
from ledger.services import InsufficientItems
from play_sessions.core import club_today
from player_characters import life
from quests import services
from quests.models import Quest
from quests.turnin import turnin_context


class DashboardQuestTurninView(DashboardHTMXView):
    """HTMX partial endpoint for quest turn-in modal.

    GET: Returns the turn-in modal fragment (quests/play/_turn_in_modal.html)
    POST: Processes the turn-in using quests.services.turn_in(), returns HX-Trigger
          to close modal, show toast, and refresh dashboard
    """

    http_method_names = ["get", "post"]

    def dispatch(self, request, *args, **kwargs):
        self.club = request.club
        self.character = self.get_character_or_404(request)
        self.quest = self.get_club_object_or_404(request, Quest, pk=kwargs["quest_pk"])
        today = club_today(self.club)

        # Verify quest is live (404 before method dispatch)
        if not self.quest.is_live_on(today):
            raise Http404("Quest is not live.")

        return super().dispatch(request, *args, **kwargs)

    def get_context(self):
        """One context dict shared by GET and both 400 re-renders."""
        context = turnin_context(self.quest, self.character)
        context["club"] = self.club
        context["quest"] = self.quest
        context["character"] = self.character
        context["blocked_reason"] = None

        # Check blockers (same logic as quests.views.play.detail)
        turnin_rows = context["turnin_rows"]
        club_left = services.completions_left(self.quest)
        char_left = services.character_completions_left(self.quest, self.character)
        missing = services.missing_items(self.quest, self.character)

        if not turnin_rows:
            context["blocked_reason"] = "This quest has no requirements."
        elif club_left == 0:
            context["blocked_reason"] = "This quest is full."
        elif char_left == 0:
            context["blocked_reason"] = (
                f"{self.character} has completed this quest the maximum number of times."
            )
        elif missing:
            context["blocked_reason"] = _missing_text(missing)

        # Claim link: only when the inventory lock (not death/archive) is the active block.
        lock_url = None
        if self.character is not None:
            lock_reason = life.inventory_lock_reason(self.character)
            buy_reason = life.buy_block_reason(self.character)
            if lock_reason and buy_reason == lock_reason:
                lock_url = life.inventory_lock_url(self.character)
        context["lock_url"] = lock_url

        return context

    def get(self, request, club_slug, quest_pk):
        return self.htmx_modal_response(
            request, "quests/play/_turn_in_modal.html", self.get_context()
        )

    def post(self, request, club_slug, quest_pk):
        try:
            services.turn_in(self.quest, self.character, request.user)
        except InsufficientItems:
            # Re-render modal with error
            context = self.get_context()
            context["blocked_reason"] = _missing_text(
                services.missing_items(self.quest, self.character)
            )
            return self.htmx_error_response(request, "quests/play/_turn_in_modal.html", context)
        except services.QuestNotLive:
            return self.htmx_trigger_response(
                triggers={"toast": {"message": "Quest is no longer live.", "type": "error"}},
                status=400,
            )
        except services.QuestError as e:
            context = self.get_context()
            context["blocked_reason"] = str(e)
            return self.htmx_error_response(request, "quests/play/_turn_in_modal.html", context)

        # Success - return 204 with HX-Trigger to close modal, show toast, refresh dashboard
        return self.htmx_trigger_response(
            triggers={
                "appModalClose": True,
                "toast": {"message": "Quest turned in successfully.", "type": "success"},
                "questCompleted": True,
            }
        )


def _missing_text(missing):
    return "Missing " + ", ".join(f"{n} x {item}" for item, n in missing) + "."
