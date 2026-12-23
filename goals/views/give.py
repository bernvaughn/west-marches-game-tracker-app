"""Give action (slice S3): a player gives from the selected character."""

from dataclasses import dataclass

from django import forms
from django.contrib import messages
from django.http import HttpResponse
from django.shortcuts import redirect
from django.template.loader import render_to_string
from django.urls import reverse
from django.views import View

from accounts.features import feature_enabled
from accounts.htmx import is_htmx, set_hx_headers
from accounts.mixins import CharacterContextMixin, ClubContextMixin
from accounts.scoping import club_get_object_or_404
from downtime import services as downtime
from ledger.coins import CoinsField, format_coins
from ledger.services import LedgerService
from player_characters.life import act_block_reason
from player_characters.selection import selected_character

from ..giving import GiveError, goal_closed_reason
from ..giving import give as give_to_goal
from ..models import ClubGoal
from ..progress import goal_helpers, goal_needs, goal_percent, need_key, need_rows
from ..rewards import reward_name


def _holdings(character):
    ledger = LedgerService()
    return ledger.coin_balance(character), ledger.item_quantities(character)


def _shown_needs(goal, character):
    """(need, have) for each unmet need the character holds some of."""
    coins, items = _holdings(character)
    points_on = feature_enabled(goal.club, "downtime")
    rows = []
    for need in goal_needs(goal):
        if need.met:
            continue
        if need.kind == "coins":
            have = coins
        elif need.kind == "item":
            have = items.get(need.item.pk, 0)
        else:
            have = downtime.balance(character) if points_on else 0
        if have > 0:
            rows.append((need, have))
    return rows


class GiveForm(forms.Form):
    character = forms.IntegerField(widget=forms.HiddenInput)

    def __init__(self, *args, goal, character, **kwargs):
        super().__init__(*args, **kwargs)
        self.goal = goal
        self.give_character = character
        self.initial["character"] = character.pk
        self.item_fields = {}
        for need, have in _shown_needs(goal, character):
            if need.kind == "coins":
                name = "coins"
                field = CoinsField(required=False, label="Coins")
                shown = format_coins
            elif need.kind == "item":
                name = f"item_{need.item.pk}"
                field = forms.IntegerField(min_value=0, required=False, initial=0, label=need.label)
                self.item_fields[name] = need.item
                shown = str
            else:
                name = "points"
                field = forms.IntegerField(
                    min_value=0, required=False, initial=0, label="Downtime points"
                )
                shown = str
            field.help_text = (
                f"You have {shown(have)}. The goal still needs {shown(need.remaining)}."
            )
            if name != "coins":
                field.widget.attrs["min"] = "0"
            self.fields[name] = field

    def amounts(self):
        data = self.cleaned_data
        items = {
            item: data.get(name) or 0 for name, item in self.item_fields.items() if data.get(name)
        }
        return {
            "coins": data.get("coins") or 0,
            "points": data.get("points") or 0,
            "items": items,
        }


@dataclass
class GiveCard:
    open: bool
    character: object = None
    form: object = None
    summary: str = ""
    off_reason: str = ""
    points_note: str = ""
    action: str = ""
    error: str = ""
    finished_now: bool = False


def _summary(character, rows):
    parts = []
    for need, have in rows:
        if need.kind == "coins":
            parts.append(format_coins(have))
        elif need.kind == "item":
            parts.append(f"{have} {need.label}")
        else:
            parts.append(f"{have} downtime points")
    return f"{character.name} has {_join(parts)}." if parts else ""


def _join(parts):
    if len(parts) <= 1:
        return "".join(parts)
    return f"{', '.join(parts[:-1])} and {parts[-1]}"


def _pct(need):
    return min(100, need.given * 100 // need.needed)


def _progress_context(goal, before=None):
    """Keys that `_progress.html` reads, the same as the goal page builds."""
    needs = goal_needs(goal)
    helpers = goal_helpers(goal)
    percent = goal_percent(goal, needs)
    return {
        "goal": goal,
        "needs": need_rows(needs, before),
        "helpers": helpers,
        "helped_title": f"Who helped ({len(helpers)})",
        "badge_text": f"{percent}% built",
        "is_open": goal.status == ClubGoal.Status.OPEN,
    }


def give_context(request, goal) -> dict:
    """Context for the give card on the goal page: the key `give`."""
    if goal.status != ClubGoal.Status.OPEN:
        return {"give": GiveCard(open=False, off_reason=goal_closed_reason(goal))}
    card = GiveCard(open=True, action=reverse("goals:give", args=[goal.club.slug, goal.pk]))
    character = selected_character(request)
    if character is None:
        card.off_reason = "You need a character in this club to give."
        return {"give": card}
    card.character = character
    reason = act_block_reason(character)
    if reason:
        card.off_reason = reason
        return {"give": card}
    rows = _shown_needs(goal, character)
    if not rows:
        card.off_reason = f"{character.name} has nothing this goal still needs."
    else:
        card.summary = _summary(character, rows)
        card.form = GiveForm(goal=goal, character=character)
    if not feature_enabled(goal.club, "downtime") and any(
        n.kind == "points" and not n.met for n in goal_needs(goal)
    ):
        card.points_note = "Downtime is off in this club, so points cannot be given now."
    return {"give": card}


class GiveView(ClubContextMixin, CharacterContextMixin, View):
    http_method_names = ["post"]

    def post(self, request, club_slug, goal_id):
        goal = club_get_object_or_404(request, ClubGoal, pk=goal_id)
        htmx = is_htmx(request)
        before = {need_key(n): _pct(n) for n in goal_needs(goal)} if htmx else None
        back = redirect("goals:detail", club_slug=club_slug, goal_id=goal.pk)

        def fail(text, form=None):
            if not htmx:
                messages.error(request, text)
                return back
            return self.error_card(request, goal, text, form)

        character = self.get_selected_character()
        if character is None:
            return fail("Choose a character before you give.")
        if request.POST.get("character") != str(character.pk):
            return fail("Your selected character changed. Check the form and give again.")
        form = GiveForm(request.POST, goal=goal, character=character)
        if not form.is_valid():
            return fail(next(iter(form.errors.values()))[0], form)
        try:
            result = give_to_goal(goal, character, by=request.user, **form.amounts())
        except GiveError as exc:
            return fail(str(exc))
        text = self.success_text(goal, character, result)
        if not htmx:
            messages.success(request, text)
            return back
        return self.success_card(request, goal, text, before)

    @staticmethod
    def error_card(request, goal, text, form=None):
        goal.refresh_from_db()
        card = give_context(request, goal)["give"]
        card.error = text
        if form is not None and card.form is not None:
            card.form = form
        if not card.form and not card.off_reason:
            card.off_reason = "Nothing was given."
        html = render_to_string("goals/_give_card.html", {"give": card}, request=request)
        return HttpResponse(html, status=400)

    @staticmethod
    def success_card(request, goal, text, before):
        goal.refresh_from_db()
        context = give_context(request, goal)
        if goal.status != ClubGoal.Status.OPEN:
            context["give"] = GiveCard(
                open=False, finished_now=True, off_reason=goal_closed_reason(goal)
            )
        context.update(_progress_context(goal, before), oob=True)
        html = render_to_string("goals/_give_card.html", context, request=request)
        for part in ("body", "badge"):
            html += render_to_string(
                "goals/_progress.html", {**context, "part": part}, request=request
            )
        return set_hx_headers(
            HttpResponse(html), trigger={"toast": {"message": text, "type": "success"}}
        )

    @staticmethod
    def success_text(goal, character, result):
        gift = result.gift
        parts = []
        if gift.coins:
            parts.append(format_coins(gift.coins))
        parts += [f"{g.quantity} {g.item.name}" for g in gift.items.select_related("item")]
        if gift.points:
            parts.append(f"{gift.points} downtime points")
        text = f"{character.name} gave {_join(parts)} to {goal.name}."
        for cap in result.capped:
            shown = format_coins(cap.given) if cap.label == "Coins" else f"{cap.given} {cap.label}"
            text += f" The goal needed only {shown}, so the rest stayed with {character.name}."
        if result.finished:
            text += " That gift finished the goal."
            if result.opened:
                names = ", ".join(reward_name(r) for r in result.opened)
                text += f" It opened: {names}."
        return text


give = GiveView.as_view()
