"""Tap to track: spend, restore, HP, death saves and Undo. Both views take POST only."""

import secrets

from django.contrib import messages
from django.db import transaction
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect
from django.urls import reverse
from django.views.decorators.http import require_POST

from accounts.permissions import club_member_required
from core import dice

from . import access, actions, live, rests, services
from . import state as state_mod
from .models import PlayCopy, PlayCopyChange
from .tabs import SPELLS, tab_for_box, tab_query
from .templatetags.play_copy_tags import trade_name
from .tracker import Tracker

K = PlayCopyChange.Kind
AMOUNT_MAX = 9999
HP_OPS = {"damage", "heal"}
BOX_OPS = {"spend", "restore", "spend_dice"}
TRADE_OPS = {"trade"}
DEATH_OPS = {"death_mark", "death_clear"}
TEMP_OPS = {"temp_hp"}
GAIN_OPS = {"gain_temp"}
STATE_OPS = {"state_on", "state_off"}


class BadRequest(Exception):
    """A field the view cannot use."""


def _wants_json(request):
    return request.headers.get("Accept", "").startswith("application/json")


def payload(copy, announce=""):
    """The JSON the page script applies. S6 imports this after a rest."""
    tracker = Tracker.from_snapshot(copy.snapshot)
    state = state_mod.clean(copy.state, copy.snapshot)
    return {
        "state": state,
        "left": {b.key: state_mod.left(state, b) for b in tracker.boxes},
        "max_hp": tracker.max_hp,
        "death_note": actions.death_note(state),
        "announce": announce,
    }


def _hp_text(state, max_hp):
    if max_hp is None:
        text = f"HP {state['hp']}"
    else:
        text = f"HP {state['hp']} of {max_hp}"
    if state["temp_hp"]:
        text += f", temp HP {state['temp_hp']}"
    return text + "."


def _announce(copy, text, box=None):
    data = payload(copy)
    out = f"{text}. {_hp_text(data['state'], data['max_hp'])}"
    if box is not None:
        out += f" {data['left'][box.key]} of {box.count} left."
    if data["death_note"]:
        out += f" {data['death_note']}"
    return out


def _fail(request, copy, message, status):
    if _wants_json(request):
        return JsonResponse({"error": message}, status=status)
    if status == 400:
        messages.error(request, message)
        return _back(request, copy, "pc-hp")
    return HttpResponse(message, status=status)


def _back(request, copy, anchor, box=None):
    url = reverse("play_tracker:play_copy", args=[request.club.slug, copy.pk])
    query = tab_query(SPELLS) if box is not None and tab_for_box(box) == SPELLS else ""
    return redirect(f"{url}{query}#{anchor}")


def _amount(request, blank):
    raw = request.POST.get("amount", "").strip()
    if not raw:
        return blank
    if not raw.isascii() or not raw.isdigit() or int(raw) > AMOUNT_MAX:
        raise BadRequest("Type a whole number from 0 to 9999.")
    return int(raw)


def _plan_trade(request, tracker):
    use = next((b for b in tracker.boxes if b.key == request.POST.get("box")), None)
    if use is None or not use.restore_with:
        raise BadRequest("This use has no restore cost.")
    cost = next((b for b in tracker.boxes if b.key == request.POST.get("cost")), None)
    if cost is None:
        raise BadRequest("That box cannot pay.")
    amount = actions.cost_amount(use)

    def mutate(current):
        if int(current["spent"].get(use.key, 0)) < 1:
            raise BadRequest("No use to restore.")
        if not actions.can_pay(use, cost, current):
            raise BadRequest("That box cannot pay.")
        return actions.trade(current, use.key, cost.key, amount)

    text = f"{use.label}: restored, spent {trade_name(use, cost, summary=True)}"
    return (
        K.RESTORE,
        use,
        f"pc-box-{use.key}",
        text,
        mutate,
    )


def _plan_dice(request, box, current):
    if not box.die:
        raise BadRequest("This box has no dice.")
    raw = request.POST.get("amount", "").strip() or "1"
    try:
        amount = int(raw) if raw.isascii() and raw.isdigit() else 0
    except ValueError:
        amount = 0
    if amount < 1:
        raise BadRequest("Type a number of dice from 1 to 30.")

    spent = min(amount, state_mod.left(current, box)) or amount
    noun = "die" if spent == 1 else "dice"
    return (
        K.SPEND,
        box,
        f"pc-box-{box.key}",
        f"Spend {spent} {noun} from {box.label}",
        lambda s: actions.spend_many(s, box.key, box.count, amount),
    )


def _plan_wait(request, box, current):
    """Plan the spend of a box that waits some long rests after its last use."""
    high = dice.bounds(box.recharge_dice)[1]
    typed = request.POST.get("roll", "").strip()
    if typed:
        if not (typed.isascii() and typed.isdigit() and 1 <= int(typed) <= high):
            raise BadRequest(f"Type a roll from 1 to {high}.")
        wait, how = int(typed), "your roll"
    else:
        wait = dice.roll(box.recharge_dice, secrets.SystemRandom()).total
        how = f"rolled {box.recharge_dice}"
    text = f"Spend {box.label}"
    if state_mod.left(current, box) == 1:
        more = "long rest" if wait == 1 else "long rests"
        text += f": back after {wait} more {more} ({how})"
    return (
        K.SPEND,
        box,
        f"pc-box-{box.key}",
        text,
        lambda s: rests.spend_with_wait(s, box.key, box.count, wait),
    )


def _plan_state(request, tracker, snapshot):
    entry = next((s for s in tracker.states if s["key"] == request.POST.get("state")), None)
    if entry is None:
        raise BadRequest("Unknown state.")
    box = next((b for b in tracker.boxes if b.key == entry["box"]), None)
    anchor = f"pc-state-{entry['key']}"
    if request.POST.get("op") == "state_off":
        text = f"{entry['label']}: off"
        return K.RESTORE, box, anchor, text, lambda s: actions.turn_off(s, snapshot, entry["key"])
    pick = request.POST.get("pick") or None
    text = f"{entry['label']}: on"
    for found in tracker.picks:
        if found["feature"] == entry["feature"] and found["timing"] == "use":
            label = next((o["label"] for o in found["options"] if o["key"] == pick), None)
            text += f", {label}" if label else ""

    def mutate(current):
        try:
            return actions.turn_on(current, snapshot, entry["key"], pick)
        except ValueError as error:
            raise BadRequest(str(error)) from error

    return K.SPEND, box, anchor, text, mutate


def _plan_pick(request, snapshot, row, box=None):
    feature = row["feature"]
    key = request.POST.get("pick")
    option = next((o for o in row["options"] if o["key"] == key), None)
    if option is None:
        raise BadRequest(f"Choose an option for {row['label']}.")
    at_rest = row["timing"] == "long_rest"

    def mutate(current):
        if at_rest and feature in current["picked"]:
            if current["picked"][feature] == key:
                return current
            raise BadRequest("You can choose again after your next long rest.")
        if box is not None:
            if state_mod.left(current, box) < 1:
                raise BadRequest(live.NO_USES)
            current = actions.spend(current, box.key, box.count)
        try:
            return actions.choose(current, snapshot, feature, key)
        except ValueError as error:
            raise BadRequest(str(error)) from error

    anchor = f"pc-box-{box.key}" if box is not None else f"pc-pick-{feature}"
    kind = K.LONG_REST if at_rest else K.SPEND
    return kind, box, anchor, f"{row['label']}: {option['label']}", mutate


def _plan(request, tracker, current, snapshot):
    """Return (kind, box, anchor, summary, mutate) for the posted op."""
    op = request.POST.get("op", "")
    max_hp = tracker.max_hp
    if op in STATE_OPS:
        return _plan_state(request, tracker, snapshot)
    if op == "pick":
        feature = request.POST.get("feature")
        row = next(
            (row for row in live.pick_rows(snapshot, current) if row["feature"] == feature), None
        )
        if row is None:
            raise BadRequest("Unknown choice.")
        return _plan_pick(request, snapshot, row)
    if op in HP_OPS:
        amount = _amount(request, 1)
        if op == "damage":
            return K.HP, None, "pc-hp", f"Damage {amount}", lambda s: actions.damage(s, amount)
        return K.HP, None, "pc-hp", f"Heal {amount}", lambda s: actions.heal(s, amount, max_hp)
    if op in TEMP_OPS:
        amount = _amount(request, 0)
        return K.TEMP_HP, None, "pc-hp", f"Temp HP {amount}", lambda s: actions.set_temp(s, amount)
    if op in GAIN_OPS:
        box = next((b for b in tracker.boxes if b.key == request.POST.get("box")), None)
        if box is None or box.temp_hp < 1:
            raise BadRequest("This box gives no temp HP.")
        return (
            K.TEMP_HP,
            box,
            f"pc-box-{box.key}",
            f"Gain {box.temp_hp} temp HP from {box.label}",
            lambda s: actions.gain_temp(s, box.temp_hp),
        )
    if op in BOX_OPS:
        box = next((b for b in tracker.boxes if b.key == request.POST.get("box")), None)
        if box is None:
            raise BadRequest("Unknown box.")
        if op == "spend_dice":
            return _plan_dice(request, box, current)
        anchor = f"pc-box-{box.key}"
        if op == "spend":
            pick = live.box_picks(snapshot, current).get(box.key)
            if pick is not None:
                return _plan_pick(request, snapshot, pick, box)
            if box.recharge == "long_dice" and box.recharge_dice:
                return _plan_wait(request, box, current)
            return (
                K.SPEND,
                box,
                anchor,
                f"Spend {box.label}",
                lambda s: actions.spend(s, box.key, box.count),
            )
        return K.RESTORE, box, anchor, f"Restore {box.label}", lambda s: actions.restore(s, box.key)
    if op in TRADE_OPS:
        return _plan_trade(request, tracker)
    if op in DEATH_OPS:
        which = request.POST.get("which", "")
        if which not in ("success", "fail"):
            raise BadRequest("Unknown death save.")
        if op == "death_mark":
            return (
                K.DEATH_SAVE,
                None,
                "pc-hp",
                f"Death save: {which}",
                lambda s: actions.death_mark(s, which),
            )
        return (
            K.DEATH_SAVE,
            None,
            "pc-hp",
            f"Clear death save: {which}",
            lambda s: actions.death_clear(s, which),
        )
    raise BadRequest("Unknown action.")


def _guard(request, copy_pk):
    copy = access.get_copy_or_404(request, copy_pk)
    if not access.can_track(request.user, copy):
        return copy, _fail(request, copy, "This play copy is read only.", 409)
    return copy, None


def _done(request, copy, announce, anchor, box=None):
    if _wants_json(request):
        return JsonResponse(payload(copy, announce))
    messages.info(request, announce)
    return _back(request, copy, anchor, box)


@club_member_required
@require_POST
def act(request, club_slug, copy_pk):
    copy, refused = _guard(request, copy_pk)
    if refused:
        return refused
    if request.POST.get("op") == "spend_dice":
        # Plan the summary from the same locked state that the spend will update.
        with transaction.atomic():
            copy.refresh_from_db(from_queryset=PlayCopy.objects.select_for_update())
            if not access.can_track(request.user, copy):
                return _fail(request, copy, "This play copy is read only.", 409)
            return _apply_action(request, copy)
    return _apply_action(request, copy)


def _apply_action(request, copy):
    tracker = Tracker.from_snapshot(copy.snapshot)
    current = state_mod.clean(copy.state, copy.snapshot)
    try:
        kind, box, anchor, text, mutate = _plan(request, tracker, current, copy.snapshot)
        if state_mod.clean(mutate(current), copy.snapshot) == current:
            return _done(request, copy, _announce(copy, f"No change: {text}", box), anchor, box)
        services.apply_change(
            copy,
            by=request.membership,
            kind=kind,
            box_key=box.key if box else "",
            summary=actions.summary(text),
            mutate=mutate,
        )
    except BadRequest as error:
        return _fail(request, copy, str(error), 400)
    except services.ReadOnlyCopy:
        return _fail(request, copy, "This play copy is read only.", 409)
    return _done(request, copy, _announce(copy, text, box), anchor, box)


@club_member_required
@require_POST
def undo(request, club_slug, copy_pk):
    copy, refused = _guard(request, copy_pk)
    if refused:
        return refused
    try:
        change = services.undo_last(copy, by=request.membership)
    except services.ReadOnlyCopy:
        return _fail(request, copy, "This play copy is read only.", 409)
    text = (
        "Nothing to undo."
        if change is None
        else _announce(copy, f"Undone: {change.undoes.summary}")
    )
    return _done(request, copy, text, "pc-hp")
