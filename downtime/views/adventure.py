"""Downtime adventure views: Start and Continue."""

from django.contrib import messages
from django.db import transaction
from django.http import HttpResponseRedirect
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.http import require_POST

from accounts.mixins import CharacterContextMixin, ClubContextMixin
from accounts.permissions import club_member_required
from accounts.plan_gate import plan_required
from downtime import saving, services
from downtime.adventure.awards import action_awards, choice_awards, loot_hints
from downtime.adventure.gates import HIDDEN, gate_state
from downtime.models import AdventureChoice, AdventureRun, DowntimeAction
from ledger.services import item_quantities
from play_sessions.core import club_today
from player_characters import life
from player_characters.models import Character


def balance(character):
    """Helper to get character's downtime points balance."""
    return services.balance(character)


def _owned_run(request, pk):
    """Return the run only when the signed-in member owns its character."""
    return get_object_or_404(
        AdventureRun,
        pk=pk,
        action__club=request.club,
        character__owner=request.membership,
    )


@method_decorator(plan_required("adventures", "This adventure"), name="dispatch")
class StartAdventureView(ClubContextMixin, CharacterContextMixin, View):
    """Show the Start confirmation page and start a new adventure run."""

    @method_decorator(club_member_required)
    def get(self, request, club_slug, pk):
        action = get_object_or_404(DowntimeAction, pk=pk, club=request.club)
        character = self.get_selected_character()
        if character is None:
            messages.error(request, "You have no character to start an adventure with.")
            return HttpResponseRedirect(reverse("downtime:play", args=[request.club.slug]))
        # Check that the action is live
        today = club_today(request.club)
        if not action.is_live_on(today):
            messages.error(request, f"{action.name} is not available today.")
            return HttpResponseRedirect(reverse("downtime:play", args=[request.club.slug]))
        # Check that the character can act
        try:
            life.require_can_act(character)
        except life.LifeError as exc:
            messages.error(request, str(exc))
            return HttpResponseRedirect(reverse("downtime:play", args=[request.club.slug]))
        # Check if the character already has an unfinished run for this action
        unfinished_run = (
            AdventureRun.objects.filter(character=character, action=action, result_id=None)
            .order_by("-created")
            .first()
        )
        if unfinished_run:
            # Redirect to the existing run
            return HttpResponseRedirect(
                reverse("downtime:adventure_continue", args=[request.club.slug, unfinished_run.pk])
            )

        # Show the confirmation page
        cost = action.cost
        holdings = item_quantities(character)
        awards_summary = action_awards(action, character, holdings=holdings)

        goal = saving.current_goal(character)
        context = {
            "action": action,
            "cost": cost,
            "saving": goal is not None and goal.action_id == action.pk,
            "can_save": saving.can_save_for(character, action, today),
            "awards_summary": awards_summary,
            "character": character,
        }
        return render(request, "downtime/play/adventure_confirm.html", context)

    @method_decorator([club_member_required, require_POST])
    def post(self, request, club_slug, pk):
        action = get_object_or_404(DowntimeAction, pk=pk, club=request.club)
        character = self.get_selected_character()
        if character is None:
            messages.error(request, "You have no character to start an adventure with.")
            return HttpResponseRedirect(reverse("downtime:play", args=[request.club.slug]))
        # Check life state
        try:
            life.require_can_act(character)
        except life.LifeError as exc:
            messages.error(request, str(exc))
            return HttpResponseRedirect(reverse("downtime:play", args=[request.club.slug]))
        # Check if the character already has an unfinished run
        unfinished_run = (
            AdventureRun.objects.filter(character=character, action=action, result_id=None)
            .order_by("-created")
            .first()
        )
        if unfinished_run:
            # Redirect to the existing run
            return HttpResponseRedirect(
                reverse("downtime:adventure_continue", args=[request.club.slug, unfinished_run.pk])
            )

        # Start the run
        try:
            with transaction.atomic():
                locked = Character.objects.select_for_update().get(pk=character.pk)
                life.require_can_act(locked)
                run = services.start_run(
                    character, action, request.user, today=club_today(request.club)
                )
                # Redirect to the continue page for this run
                return HttpResponseRedirect(
                    reverse("downtime:adventure_continue", args=[request.club.slug, run.pk])
                )
        except services.DowntimeError as exc:
            messages.error(request, str(exc))
            return HttpResponseRedirect(reverse("downtime:play", args=[request.club.slug]))


@method_decorator(plan_required("adventures", "This adventure"), name="dispatch")
class ContinueAdventureView(ClubContextMixin, CharacterContextMixin, View):
    """Show the current prompt and allow the player to choose."""

    @method_decorator(club_member_required)
    def get(self, request, club_slug, pk):
        # Get the run
        run = _owned_run(request, pk)
        character = run.character
        # Check that the character can act
        try:
            life.require_can_act(character)
        except life.LifeError as exc:
            messages.error(request, str(exc))
            return HttpResponseRedirect(reverse("downtime:play", args=[request.club.slug]))
        # Check that the run is unfinished
        if run.result_id is not None:
            # Finished run - redirect to result
            return HttpResponseRedirect(
                reverse("downtime:result", args=[request.club.slug, run.result_id])
            )
        # Check that the run has a current prompt
        if run.current_prompt is None:
            # No current prompt - maybe the run is finished?
            messages.error(request, "This adventure run has no current prompt.")
            return HttpResponseRedirect(
                reverse("downtime:result", args=[request.club.slug, run.result_id])
            )

        # Load holdings once
        holdings = item_quantities(character) if character else None

        # Get the current prompt and its choices
        prompt = run.current_prompt

        # Hidden choices are dropped here, so the template never sees them
        visible_choices = []
        for choice in prompt.choices.order_by("order"):
            gs = gate_state(character, choice, holdings=holdings)
            if gs.state == HIDDEN:
                continue
            visible_choices.append(
                {
                    "choice": choice,
                    "state": gs.state,
                    "requirement": gs.requirement,
                    "hints": loot_hints(
                        choice_awards(choice, character, holdings=holdings),
                        f"{run.pk}-{choice.pk}",
                    ),
                }
            )

        context = {
            "run": run,
            "action": run.action,
            "prompt": prompt,
            "steps": run.steps.order_by("order"),
            "visible_choices": visible_choices,
            "holdings": holdings,
        }
        return render(request, "downtime/play/adventure_run.html", context)

    @method_decorator([club_member_required, require_POST])
    def post(self, request, club_slug, pk):
        # Get the run
        run = _owned_run(request, pk)
        character = run.character
        # Check life state
        try:
            life.require_can_act(character)
        except life.LifeError as exc:
            messages.error(request, str(exc))
            return HttpResponseRedirect(reverse("downtime:play", args=[request.club.slug]))
        # Check that the run is unfinished
        if run.result_id is not None:
            # Finished run - redirect to result
            return HttpResponseRedirect(
                reverse("downtime:result", args=[request.club.slug, run.result_id])
            )
        # Check that the run has a current prompt
        if run.current_prompt is None:
            messages.error(request, "This adventure run has no current prompt.")
            return HttpResponseRedirect(reverse("downtime:play", args=[request.club.slug, pk]))
        # Load holdings once
        holdings = item_quantities(character) if character else None

        # Get the current prompt and its choices
        prompt = run.current_prompt

        # Find the chosen choice
        try:
            choice_id = int(request.POST["choice_id"])
        except (KeyError, ValueError):
            messages.error(
                request, "That choice did not go through. Pick one of the choices again."
            )
            return HttpResponseRedirect(
                reverse("downtime:adventure_continue", args=[request.club.slug, pk])
            )

        choice = AdventureChoice.objects.filter(pk=choice_id, prompt_id=prompt.id).first()
        if not choice:
            messages.error(request, "Choice not found.")
            return HttpResponseRedirect(
                reverse("downtime:adventure_continue", args=[request.club.slug, pk])
            )

        # Check gate state
        gs = gate_state(character, choice, holdings=holdings)
        if gs.state != "open":
            messages.error(request, "That choice is not available.")
            return HttpResponseRedirect(
                reverse("downtime:adventure_continue", args=[request.club.slug, pk])
            )

        # Choose
        try:
            with transaction.atomic():
                # Lock character
                locked = Character.objects.select_for_update().get(pk=character.pk)
                life.require_can_act(locked)
                # Choose
                services.choose(character, run.id, prompt.id, choice.id, request.user)
                # Reload the run to see if it has a next prompt or a result
                run.refresh_from_db()
                if run.current_prompt_id is not None:
                    # Intermediate choice - continue to next prompt
                    return HttpResponseRedirect(
                        reverse("downtime:adventure_continue", args=[request.club.slug, run.pk])
                    )
                else:
                    # Final choice - show result
                    return HttpResponseRedirect(
                        reverse("downtime:result", args=[request.club.slug, run.result_id])
                        + "?spin=1"
                    )
        except services.DowntimeError as exc:
            messages.error(request, str(exc))
            return HttpResponseRedirect(
                reverse("downtime:adventure_continue", args=[request.club.slug, pk])
            )
