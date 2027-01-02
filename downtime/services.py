"""Downtime point services."""

import bisect
import datetime
import itertools
import secrets

from django.db import transaction
from django.db.models import Count, Sum
from django.db.models.functions import Coalesce
from django.utils import timezone

from core import request_memo
from core.request_memo import memo
from downtime.adventure.awards import action_awards, choice_awards
from downtime.adventure.gates import gate_state
from downtime.models import (
    AdventureChoice,
    AdventureOutcome,
    AdventurePrompt,
    AdventureRun,
    AdventureRunStep,
    DowntimePointEntry,
    DowntimeResult,
    SavingGoal,
)
from ledger.services import Line
from ledger.services import record as ledger_record
from play_sessions.core import club_today, from_club_local, to_club_local
from player_characters import life
from player_characters.models import Character

__all__ = [
    "DowntimeError",
    "InsufficientPoints",
    "CharacterBlocked",
    "WeeklyLimitReached",
    "week_start",
    "starts_this_week",
    "starts_left_this_week",
    "balance",
    "award",
    "chances",
    "spend",
    "start_run",
    "choose",
    "finish",
    "action_awards",
    "choice_awards",
]


class DowntimeError(Exception):
    pass


class InsufficientPoints(DowntimeError):
    pass


class CharacterBlocked(DowntimeError):
    pass


class WeeklyLimitReached(DowntimeError):
    pass


def week_start(club, now=None):
    """The aware start of the club week: Monday 00:00 in the club time zone."""
    local = to_club_local(club, now or timezone.now())
    monday = local.date() - datetime.timedelta(days=local.weekday())
    return from_club_local(club, datetime.datetime.combine(monday, datetime.time.min))


def starts_this_week(character, actions, now=None):
    """Map action id to this character's starts of it this club week, for limited actions."""
    actions = [a for a in actions if a.per_week_limit is not None]
    if not actions:
        return {}
    sources = {}
    for action in actions:
        sources[f"downtime_action:{action.pk}"] = action.pk
        sources[f"downtime_adventure_run:{action.pk}"] = action.pk
    rows = (
        DowntimePointEntry.objects.filter(
            character=character,
            kind=DowntimePointEntry.Kind.SPEND,
            source__in=sources,
            created__gte=week_start(character.club, now),
        )
        .values("source")
        .annotate(n=Count("pk"))
    )
    counts = {action.pk: 0 for action in actions}
    for row in rows:
        counts[sources[row["source"]]] += row["n"]
    return counts


def starts_left_this_week(character, action, now=None):
    """Starts left this club week, or None when the action has no limit."""
    if action.per_week_limit is None:
        return None
    used = starts_this_week(character, [action], now)[action.pk]
    return max(action.per_week_limit - used, 0)


def _check_weekly_limit(character, action):
    if starts_left_this_week(character, action) == 0:
        raise WeeklyLimitReached(
            f"You have done {action.name} the most times allowed this week. Try again next week."
        )


def _weighted_pick(rng, entries):
    """Return (entry, u): a weighted pick and the roll u in [0, 1) that made it.

    Same arithmetic as `Random.choices(entries, weights, k=1)`, so odds are unchanged.
    """
    cum = list(itertools.accumulate(e.weight for e in entries))
    u = rng.random()
    index = bisect.bisect(cum, u * cum[-1], 0, len(cum) - 1)
    return entries[index], u


def balance(character):
    if getattr(character, "pk", None) is None:
        return _balance(character)
    return memo(("balance", character.pk), lambda: _balance(character))


def prime_balances(characters):
    """Store the point balance of each character in the request memo with one grouped query."""
    if not request_memo.is_active():
        return
    todo = [c for c in characters if c.pk and not request_memo.has(("balance", c.pk))]
    if not todo:
        return
    rows = (
        DowntimePointEntry.objects.filter(character__in=todo)
        .values("character_id")
        .annotate(t=Sum("delta"))
    )
    totals = {r["character_id"]: r["t"] for r in rows}
    for c in todo:
        memo(("balance", c.pk), lambda c=c: totals.get(c.pk) or 0)


def _balance(character):
    return DowntimePointEntry.objects.filter(character=character).aggregate(
        total=Coalesce(Sum("delta"), 0)
    )["total"]


def award(characters, delta, note="", date=None, by=None, kind="award", source="", *, club=None):
    """Write one point entry per character; refuse a negative resulting balance."""
    if isinstance(characters, Character):
        characters = [characters]
    # One entry and one balance check per character, even if listed twice.
    unique = {}
    for c in characters:
        unique.setdefault(c.pk, c)
    characters = list(unique.values())
    if not characters:
        raise DowntimeError("No characters given.")
    if not delta:
        raise DowntimeError("Delta cannot be zero.")
    if kind not in DowntimePointEntry.Kind.values:
        raise DowntimeError(f"Unknown kind: {kind}")
    club_ids = {c.club_id for c in characters}
    if len(club_ids) > 1:
        raise DowntimeError("Characters belong to more than one club.")
    if club is not None and club_ids != {club.pk}:
        raise DowntimeError("Character is not in this club.")
    date = date or club_today(club or characters[0].club)
    pks = {c.pk for c in characters}
    with transaction.atomic():
        list(Character.objects.select_for_update().filter(pk__in=pks).order_by("pk"))
        for c in characters:
            if balance(c) + delta < 0:
                raise InsufficientPoints(f"{c} does not have enough downtime points.")
        return [
            DowntimePointEntry.objects.create(
                character=c,
                delta=delta,
                note=note,
                date=date,
                kind=kind,
                created_by=by,
                source=source,
            )
            for c in characters
        ]


def chances(entries):
    """[(entry, percent)] with percent = weight / total weight * 100 (unrounded)."""
    entries = list(entries)
    total = sum(e.weight for e in entries)
    if not total:
        return [(e, 0) for e in entries]
    return [(e, e.weight * 100 / total) for e in entries]


def spend(character, action, by, rng=None, *, today=None):
    """Spend points on an action and return the DowntimeResult.

    In one transaction: lock the character, check the action is live and has plain entries,
    check the balance covers action.cost, pick an entry weighted by weight, write a
    ``spend`` entry, give coins and items through ``ledger.services.record`` (kind
    "award") and store a DowntimeResult. Raise InsufficientPoints or DowntimeError on
    refusal.
    """
    if action.club_id != character.club_id:
        raise DowntimeError("That action is not available in this club.")
    today = today or club_today(action.club)
    with transaction.atomic():
        locked = Character.objects.select_for_update().get(pk=character.pk)
        try:
            life.require_can_act(locked)
        except life.LifeError as exc:
            raise CharacterBlocked(str(exc)) from exc
        if not action.is_live_on(today):
            raise DowntimeError(f"{action.name} is not available today.")
        entries = list(action.plain_entries().prefetch_related("items__item"))
        if not entries:
            if action.is_adventure:
                raise DowntimeError(f"{action.name} has an adventure.")
            raise DowntimeError(f"{action.name} has no rewards yet.")
        _check_weekly_limit(character, action)
        if balance(character) < action.cost:
            raise InsufficientPoints(f"{character} does not have enough downtime points.")
        rng = rng or secrets.SystemRandom()
        entry, roll = _weighted_pick(rng, entries)
        DowntimePointEntry.objects.create(
            character=character,
            delta=-action.cost,
            note=f"{action.name}: {entry.label}",
            date=today,
            kind=DowntimePointEntry.Kind.SPEND,
            created_by=by,
            source=f"downtime_action:{action.pk}",
        )
        SavingGoal.objects.filter(character=character, action=action).delete()
        lines = []
        if entry.coins:
            lines.append(Line(coins=entry.coins))
        lines.extend(Line(ei.item, ei.quantity) for ei in entry.items.all())
        ledger_entry = None
        if lines:
            ledger_entry = ledger_record(
                character,
                "award",
                lines,
                note=f"Downtime: {action.name} - {entry.label}",
                actor=by,
            )
        return DowntimeResult.objects.create(
            character=character,
            action=action,
            entry=entry,
            ledger_entry=ledger_entry,
            roll=roll,
        )


def start_run(character, action, by, *, today=None):
    """Start a new adventure run, spending points and creating the run.

    In one transaction: lock the character, check life, action availability,
    balance, and that the action has an adventure tree. Create a spend entry
    and an AdventureRun with the root prompt selected.
    """
    if action.club_id != character.club_id:
        raise DowntimeError("That action is not available in this club.")
    today = today or club_today(action.club)
    with transaction.atomic():
        locked = Character.objects.select_for_update().get(pk=character.pk)
        try:
            life.require_can_act(locked)
        except life.LifeError as exc:
            raise CharacterBlocked(str(exc)) from exc
        if not action.is_live_on(today):
            raise DowntimeError(f"{action.name} is not available today.")
        _check_weekly_limit(character, action)
        if balance(character) < action.cost:
            raise InsufficientPoints(f"{character} does not have enough downtime points.")
        # Check that the action has an adventure tree (at least one root prompt)
        if not action.is_adventure:
            raise DowntimeError(f"{action.name} does not have an adventure tree.")
        # Find the root prompt (is_root=True)
        root_prompt = action.prompts.get(is_root=True)
        if not root_prompt:
            raise DowntimeError(f"{action.name} has no root prompt.")
        # Create spend entry
        DowntimePointEntry.objects.create(
            character=character,
            delta=-action.cost,
            note=f"{action.name}: {root_prompt.text}",
            date=today,
            kind=DowntimePointEntry.Kind.SPEND,
            created_by=by,
            source=f"downtime_adventure_run:{action.pk}",
        )
        SavingGoal.objects.filter(character=character, action=action).delete()
        # Create the run
        run = AdventureRun.objects.create(
            character=character,
            action=action,
            current_prompt=root_prompt,
        )
        return run


def choose(character, run_id, prompt_id, choice_id, by, rng=None):
    """Choose a prompt or outcome for a run.

    Locks the character, re-checks life state and gate status, appends a step
    with snapshots, and handles outcomes with weighted picks and ledger notes.
    """
    if rng is None:
        rng = secrets.SystemRandom()
    with transaction.atomic():
        # Lock character
        locked = Character.objects.select_for_update().get(pk=character.pk)
        try:
            life.require_can_act(locked)
        except life.LifeError as exc:
            raise CharacterBlocked(str(exc)) from exc

        # Load run
        run = AdventureRun.objects.select_for_update().get(pk=run_id)
        if run.character_id != character.pk:
            raise DowntimeError("That run is not for this character.")
        action = run.action
        # Refuse a finished run
        if run.result_id is not None:
            raise DowntimeError("That run has already finished.")
        # Check prompt matches current_prompt
        if run.current_prompt_id != prompt_id:
            raise DowntimeError("Prompt ID does not match current prompt.")
        # Load choice
        choice = AdventureChoice.objects.get(pk=choice_id)
        if choice.prompt_id != prompt_id:
            raise DowntimeError("Choice does not belong to the prompt.")
        # Check gate state
        gate_state_obj = gate_state(character, choice)
        if gate_state_obj.state != "open":
            raise DowntimeError("Choice is not available.")
        # Append step with snapshots
        prompt_text = run.current_prompt.text
        choice_label = choice.label
        AdventureRunStep.objects.create(
            run=run,
            prompt=run.current_prompt,
            choice=choice,
            order=run.steps.count() + 1,
            prompt_text=prompt_text,
            choice_label=choice_label,
        )
        # Update current_prompt if this choice leads to another prompt
        if choice.next_prompt_id:
            run.current_prompt = AdventurePrompt.objects.get(pk=choice.next_prompt_id)
            run.save(update_fields=["current_prompt"])
            return run

        # Handle outcome
        if choice.outcome_id:
            outcome = AdventureOutcome.objects.get(pk=choice.outcome_id)
            entries = list(outcome.entries.all())
            if not entries:
                raise DowntimeError("Outcome has no entries.")
            # Weighted pick
            entry, roll = _weighted_pick(rng, entries)
            # Build path from saved steps
            path = []
            for s in run.steps.all():
                path.append(
                    {
                        "prompt_text": s.prompt_text,
                        "choice_label": s.choice_label,
                    }
                )
            # Create DowntimeResult
            ledger_note = f"Downtime: {action.name} - {entry.label}"
            ledger_lines = []
            if entry.coins:
                ledger_lines.append(Line(coins=entry.coins))
            ledger_lines.extend(Line(ei.item, ei.quantity) for ei in entry.items.all())
            ledger_entry = None
            if ledger_lines:
                ledger_entry = ledger_record(
                    character,
                    "award",
                    ledger_lines,
                    note=ledger_note,
                    actor=by,
                )
            result = DowntimeResult.objects.create(
                character=character,
                action=action,
                entry=entry,
                ledger_entry=ledger_entry,
                roll=roll,
                path=path,
            )
            # Clear current_prompt
            run.current_prompt = None
            run.result = result
            run.save(update_fields=["current_prompt", "result"])
            return result

        return run


def finish(character, run_id, prompt_id, choice_id, by, rng=None):
    """Finish a run after choosing an outcome.

    Same as ``choose`` but requires an outcome choice and clears the current prompt.
    """
    if rng is None:
        rng = secrets.SystemRandom()
    with transaction.atomic():
        # Lock character
        locked = Character.objects.select_for_update().get(pk=character.pk)
        try:
            life.require_can_act(locked)
        except life.LifeError as exc:
            raise CharacterBlocked(str(exc)) from exc

        # Load run
        run = AdventureRun.objects.select_for_update().get(pk=run_id)
        if run.character_id != character.pk:
            raise DowntimeError("That run is not for this character.")
        # Check prompt matches current_prompt
        if run.current_prompt_id != prompt_id:
            raise DowntimeError("Prompt ID does not match current prompt.")
        # Load choice
        choice = AdventureChoice.objects.get(pk=choice_id)
        if choice.prompt_id != prompt_id:
            raise DowntimeError("Choice does not belong to the prompt.")
        # Check gate state
        gate_state_obj = gate_state(character, choice)
        if gate_state_obj.state != "open":
            raise DowntimeError("Choice is not available.")
        # Check that choice leads to outcome
        if not choice.outcome_id:
            raise DowntimeError("Choice must lead to an outcome.")
        outcome = AdventureOutcome.objects.get(pk=choice.outcome_id)
        entries = list(outcome.entries.all())
        if not entries:
            raise DowntimeError("Outcome has no entries.")
        # Weighted pick
        entry, roll = _weighted_pick(rng, entries)
        # Build path
        path = []
        for s in run.steps.all():
            path.append(
                {
                    "prompt_text": s.prompt_text,
                    "choice_label": s.choice_label,
                }
            )
        # Add current step
        path.append(
            {
                "prompt_text": run.current_prompt.text,
                "choice_label": choice.label,
            }
        )
        # Create DowntimeResult
        ledger_note = f"Downtime: {run.action.name} - {entry.label}"
        ledger_lines = []
        if entry.coins:
            ledger_lines.append(Line(coins=entry.coins))
        ledger_lines.extend(Line(ei.item, ei.quantity) for ei in entry.items.all())
        ledger_entry = None
        if ledger_lines:
            ledger_entry = ledger_record(
                character,
                "award",
                ledger_lines,
                note=ledger_note,
                actor=by,
            )
        result = DowntimeResult.objects.create(
            character=character,
            action=run.action,
            entry=entry,
            ledger_entry=ledger_entry,
            roll=roll,
            path=path,
        )
        # Clear current_prompt
        run.current_prompt = None
        run.save(update_fields=["current_prompt"])

        return result
