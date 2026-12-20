"""The Hit points page: choose, undo, clear, set, replace the hand number, and history."""

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from accounts.permissions import club_member_required
from accounts.scoping import club_get_object_or_404
from player_characters import life, setup
from player_characters.access import can_edit_character, require_inventory_access
from player_characters.models import Character

from . import hit_points as hp
from . import hp_choices
from .build import load_build
from .forms_hp import ChooseForm, NoteForm, SetForm
from .models import HitPointLevel
from .panel_hp import method_label


def _load(request, pk):
    character = club_get_object_or_404(request, Character, pk=pk)
    require_inventory_access(request.user, character)
    return character


def _membership(request):
    return getattr(request, "membership", None)


def _page_url(request, character):
    return reverse("character_build:hit_points", args=[request.club.slug, character.pk])


def _rows(request, character, levels, membership):
    staff = hp.can_correct(membership, character)
    out = []
    for lv in levels:
        row = lv.row
        undo = bool(row is not None and not staff and hp_choices.can_undo(membership, row))
        clear = bool(row is not None and staff and row.method != HitPointLevel.Method.HAND)
        out.append(
            {
                "lv": lv,
                "label": method_label(lv),
                "value": lv.value,
                "can_undo": undo,
                "can_clear": clear,
                "clear_url": (
                    reverse(
                        "character_build:hit_point_clear",
                        args=[request.club.slug, character.pk, row.pk],
                    )
                    if undo or clear
                    else ""
                ),
            }
        )
    return out


def _render(request, character, *, choose_form=None, replace_form=None, set_form=None, status=200):
    membership = _membership(request)
    state = load_build(character)
    levels = hp.levels(character, build=state)
    methods = hp_choices.allowed_methods(hp.rule_for(character.club))
    can_choose = hp.can_choose(membership, character)
    can_correct = hp.can_correct(membership, character)
    pending = [lv for lv in levels if lv.pending]
    hand_levels = [lv for lv in levels if lv.method == "hand" and not lv.first_level]
    has_hand = hp.has_hand_number(character, build=state)
    replace_open = (
        can_choose
        and has_hand
        and not any(lv.die is None for lv in levels)
        and request.GET.get("replace") == "1"
    ) or replace_form is not None
    if can_choose and pending and choose_form is None:
        choose_form = ChooseForm(levels=pending, methods=methods, prefix="choose")
    if replace_open and replace_form is None:
        replace_form = ChooseForm(levels=hand_levels, methods=methods, prefix="replace")
    settable = [lv for lv in levels if lv.row is not None and lv.method != "hand"] + [
        lv for lv in pending
    ]
    if can_correct and set_form is None:
        set_form = SetForm(levels=settable)
    missing = sorted({lv.class_name for lv in levels if lv.die is None})
    in_setup = bool(character.setup_open and can_edit_character(request.user, character))
    next_url = ""
    if in_setup:
        following = setup.step_after(character, "hit_points")
        next_url = following.url if following else setup.hub_url(character)
    ctx = {
        "in_setup": in_setup,
        "next_url": next_url,
        "character": character,
        "club": request.club,
        "rows": _rows(request, character, levels, membership),
        "choose_form": choose_form if can_choose and pending else None,
        "replace_form": replace_form,
        "set_form": set_form if can_correct and settable else None,
        "has_hand": has_hand,
        "can_replace": can_choose and has_hand and not missing,
        "can_restore": hp_choices.can_restore_hand(membership, character),
        "need_note": can_correct,
        "missing_die": missing,
        "missing_die_msg": "Ask a club admin to set the hit die of " + ", ".join(missing) + ".",
        "block_reason": "" if life.can_act(character) else life.act_block_reason(character),
        "sheet_url": reverse("characters:detail", args=[request.club.slug, character.pk]),
        "history_url": reverse(
            "character_build:hit_points_history", args=[request.club.slug, character.pk]
        ),
        "page_url": _page_url(request, character),
        "replace_url": _page_url(request, character) + "?replace=1",
    }
    return render(request, "character_build/hit_points.html", ctx, status=status)


@club_member_required
def hit_points(request, club_slug, pk):
    """Show the page (GET) or run one action (POST)."""
    character = _load(request, pk)
    if request.method != "POST":
        return _render(request, character)
    membership = _membership(request)
    action = request.POST.get("action", "")
    try:
        if action == "choose":
            return _choose(request, character, membership)
        if action == "replace":
            return _replace(request, character, membership)
        if action == "restore":
            return _restore(request, character, membership)
        if action == "set":
            return _set(request, character, membership)
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
        return _render(request, character, status=400)
    raise PermissionDenied


def _choose(request, character, membership):
    if not hp.can_choose(membership, character):
        raise PermissionDenied
    levels = hp.pending_levels(character)
    methods = hp_choices.allowed_methods(hp.rule_for(character.club))
    form = ChooseForm(request.POST, levels=levels, methods=methods, prefix="choose")
    if not levels or not form.is_valid():
        return _render(request, character, choose_form=form, status=400)
    hp_choices.choose(character, form.picks(), by=membership)
    messages.success(request, "Your hit points are saved.")
    return setup.redirect_after_save(
        request, character, "hit_points", _page_url(request, character)
    )


def _replace(request, character, membership):
    if not hp.can_choose(membership, character):
        raise PermissionDenied
    levels = [lv for lv in hp.levels(character) if lv.method == "hand" and not lv.first_level]
    methods = hp_choices.allowed_methods(hp.rule_for(character.club))
    form = ChooseForm(request.POST, levels=levels, methods=methods, prefix="replace")
    if not form.is_valid():
        return _render(request, character, replace_form=form, status=400)
    hp_choices.replace_hand(character, form.picks(), by=membership)
    messages.success(request, "The hand-entered number is replaced by hit points for each level.")
    return redirect(_page_url(request, character))


def _restore(request, character, membership):
    if not hp_choices.can_restore_hand(membership, character):
        raise PermissionDenied
    hp_choices.restore_hand(character, by=membership)
    messages.success(request, "The hand-entered number is back.")
    return redirect(_page_url(request, character))


def _set(request, character, membership):
    if not hp.can_correct(membership, character):
        raise PermissionDenied
    levels = [lv for lv in hp.levels(character) if not lv.first_level and lv.die]
    form = SetForm(request.POST, levels=[lv for lv in levels if lv.method != "hand"])
    if not form.is_valid():
        return _render(request, character, set_form=form, status=400)
    lv = form.target()
    hp_choices.set_value(
        character,
        lv.character_class,
        lv.class_level,
        form.cleaned_data["value"],
        by=membership,
        note=form.cleaned_data["note"],
    )
    messages.success(request, "The level is set.")
    return redirect(_page_url(request, character))


@club_member_required
@require_GET
def history(request, club_slug, pk):
    """List every change of the hit points, newest first."""
    character = _load(request, pk)
    ctx = {
        "character": character,
        "club": request.club,
        "entries": hp_choices.history(character),
        "page_url": _page_url(request, character),
    }
    return render(request, "character_build/hit_points_history.html", ctx)


@club_member_required
@require_POST
def clear(request, club_slug, pk, row_pk):
    """The owner undoes a fixed level, or a GM or club admin clears a level with a note."""
    character = _load(request, pk)
    membership = _membership(request)
    row = get_object_or_404(
        HitPointLevel.objects.select_related("character"), pk=row_pk, character=character
    )
    staff = hp.can_correct(membership, character)
    if not hp_choices.can_undo(membership, row):
        raise PermissionDenied
    try:
        if staff:
            form = NoteForm(request.POST, need_note=True)
            if not form.is_valid():
                raise ValidationError("Write a note to say why you clear this level.")
            hp_choices.clear(row, by=membership, note=form.cleaned_data["note"])
        else:
            hp_choices.undo(row, by=membership)
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
    else:
        messages.success(request, "The level is cleared. It waits for new hit points.")
    return redirect(_page_url(request, character))
