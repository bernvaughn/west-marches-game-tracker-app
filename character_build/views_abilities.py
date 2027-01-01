"""The page where a character's ability scores are rolled, assigned, undone and read back."""

import copy
import dataclasses

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from accounts.permissions import club_member_required
from accounts.scoping import club_get_object_or_404
from character_options import rules as option_rules
from player_characters import life, setup
from player_characters.access import owns_character, require_inventory_access
from player_characters.models import Character
from player_characters.sheet import ability_modifier, format_modifier

from . import ability_methods, ability_scores, choices, numbers, panel_numbers
from .ability_hints import class_hint
from .build import load_build, pending_parts
from .forms_abilities import AssignForm, NoteForm

HAND_WARNING = (
    "Your scores were entered by hand. From now on, species, background and feat "
    "bonuses add to these numbers."
)


def _load(request, pk):
    character = club_get_object_or_404(request, Character, pk=pk)
    require_inventory_access(request.user, character)
    return character


def _page_url(request, character, method=""):
    url = reverse("character_build:abilities", args=[request.club.slug, character.pk])
    return f"{url}?method={method}" if method else url


def _wants_confirm(post):
    """Tell a confirm from a preview. The setup button sends only the hidden confirm field."""
    action = post.get("action")
    return action == "confirm" or (action is None and "confirm" in post)


def _error_summary(form):
    """List the errors of a bound form for the summary box."""
    if form is None or not form.is_bound or not form.errors:
        return []
    items = [
        (form.errors[name][0], "#" + form[name].id_for_label)
        for name in form.fields
        if name in form.errors
    ]
    items += [(message, "#abilities-form") for message in form.non_field_errors()]
    seen = set()
    unique = []
    for message, anchor in items:
        if message not in seen:
            seen.add(message)
            unique.append((message, anchor))
    return unique


def _stored(character):
    return {key: getattr(character, key) for key in ability_methods.ability_keys()}


def _preview_block(character, state, method, scores):
    """Return one short row and the full working of each ability, and the other numbers."""
    before = numbers.sheet_numbers(character, build=state)
    changed = copy.copy(character)
    for key, value in scores.items():
        setattr(changed, key, value)
    changed.ability_method = method
    after = numbers.sheet_numbers(changed, build=dataclasses.replace(state, character=changed))
    labels = {label for _key, _short, label in option_rules.ABILITIES}
    stored = _stored(character)
    rows = [
        _short_row(label, before[("ability", key)], after[("ability", key)], stored[key])
        for key, _short, label in option_rules.ABILITIES
    ]
    others = [
        change
        for change in ability_scores.preview(character, method, scores, build=state)
        if change.label not in labels
    ]
    hand = not character.ability_method and any(v is not None for v in _stored(character).values())
    return {"rows": rows, "others": others, "hand_warning": HAND_WARNING if hand else ""}


def _worked_one(all_numbers, key):
    return panel_numbers.working(all_numbers[("ability", key)])


def _short_row(label, before, after, stored):
    """Build the one-line text of an ability and keep its full working for the details."""
    total = after.total
    text = "—" if total is None else f"{total} ({format_modifier(ability_modifier(total))})"
    old = before.total if stored is not None and before.total is not None else None
    return {
        "label": label,
        "new_text": text,
        "old_text": "" if old is None else str(old),
        "after": panel_numbers.working(after),
    }


def _render(request, character, method, allowed, form=None, preview=None, status=200):
    user = request.user
    state = load_build(character)
    saved_rules = ability_scores.rules_for(character.club)
    is_owner = owns_character(user, character)
    roll = ability_scores.latest_roll(character)
    if form is None and method:
        form = AssignForm(
            method=method,
            numbers=roll.totals if roll else [],
            rules=saved_rules,
            need_note=not is_owner,
        )
    current = numbers.sheet_numbers(character, build=state)
    pending_url = ""
    if (
        character.ability_method
        and pending_parts(character, build=state)
        and choices.can_make_pick(user, character)
    ):
        pending_url = reverse(
            "character_build:choices_deck", args=[request.club.slug, character.pk]
        )
    can_act = life.can_act(character)
    ctx = {
        "character": character,
        "class_hint": class_hint(character),
        "club": request.club,
        "allowed": allowed,
        "tabs": [
            {
                "key": m,
                "label": ability_methods.METHOD_LABELS[m],
                "active": m == method,
                "url": _page_url(request, character, m),
            }
            for m in allowed
        ],
        "subtitle": character.name
        + (
            f" · {ability_methods.BASE_LABELS[character.ability_method]}"
            if character.ability_method in ability_methods.BASE_LABELS
            else ""
        ),
        "error_summary": _error_summary(form),
        "error_summary_heading": "Fix these problems to save your scores.",
        "undo_title": "Undo" if is_owner else "Change",
        "confirm_label": "Change" if (not is_owner and character.ability_method) else "Confirm",
        "method": method,
        "form": form,
        "preview": preview,
        "spent": form.spent() if form is not None else None,
        "budget": saved_rules.point_buy_budget,
        "left": None,
        "current": [_worked_one(current, key) for key in ability_methods.ability_keys()],
        "base_label": ability_methods.BASE_LABELS.get(character.ability_method, ""),
        "latest_roll": roll,
        "can_roll": ability_scores.can_roll(user, character),
        "roll_needs_note": roll is not None,
        "can_undo": ability_scores.can_undo(user, character),
        "is_owner": is_owner,
        "need_note": not is_owner,
        "block_reason": "" if can_act else life.act_block_reason(character),
        "pending_url": pending_url,
        "sheet_url": reverse("characters:detail", args=[request.club.slug, character.pk]),
        "history_url": reverse(
            "character_build:abilities_history", args=[request.club.slug, character.pk]
        ),
        "page_url": _page_url(request, character),
    }
    if ctx["spent"] is not None:
        ctx["left"] = saved_rules.point_buy_budget - ctx["spent"]
    return render(request, "character_build/abilities.html", ctx, status=status)


@club_member_required
def abilities(request, club_slug, pk):
    """Show the page (GET), or preview and confirm an assignment (POST)."""
    character = _load(request, pk)
    allowed = ability_scores.methods_for(request.user, character)
    if request.method != "POST":
        method = request.GET.get("method")
        if method not in allowed:
            method = allowed[0] if allowed else ""
        return _render(request, character, method, allowed)
    method = request.POST.get("method", "")
    if method not in allowed:
        raise PermissionDenied
    roll = ability_scores.latest_roll(character) if method == "roll" else None
    form = AssignForm(
        request.POST,
        method=method,
        numbers=roll.totals if roll else [],
        rules=ability_scores.rules_for(character.club),
        need_note=not owns_character(request.user, character),
    )
    if method == "roll" and roll is None:
        form.add_error(None, "Roll your scores first.")
    if not form.is_valid():
        return _render(request, character, method, allowed, form=form, status=400)
    scores = form.scores()
    if not _wants_confirm(request.POST):
        preview = _preview_block(character, load_build(character), method, scores)
        return _render(request, character, method, allowed, form=form, preview=preview)
    try:
        ability_scores.assign(
            character,
            method,
            scores,
            by=getattr(request, "membership", None),
            roll=roll,
            note=form.cleaned_data.get("note", ""),
        )
    except ValidationError as exc:
        for message in exc.messages:
            form.add_error(None, message)
        return _render(request, character, method, allowed, form=form, status=400)
    messages.success(request, "Your ability scores are saved.")
    character.refresh_from_db()
    return setup.redirect_after_save(request, character, "abilities", _page_url(request, character))


@club_member_required
@require_POST
def roll(request, club_slug, pk):
    """Roll six ability scores. A repeat roll by staff needs a note."""
    character = _load(request, pk)
    if not ability_scores.can_roll(request.user, character):
        raise PermissionDenied
    try:
        ability_scores.roll(
            character,
            by=getattr(request, "membership", None),
            note=request.POST.get("note", ""),
        )
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
    return redirect(_page_url(request, character, "roll"))


@club_member_required
@require_POST
def undo(request, club_slug, pk):
    """Put back the scores before the latest change."""
    character = _load(request, pk)
    if not ability_scores.can_undo(request.user, character):
        raise PermissionDenied
    form = NoteForm(request.POST, need_note=not owns_character(request.user, character))
    if not form.is_valid():
        messages.error(request, "Write a note to say why you change these scores.")
        return redirect(_page_url(request, character))
    try:
        ability_scores.undo(
            character,
            by=getattr(request, "membership", None),
            note=form.cleaned_data["note"],
        )
    except ValidationError as exc:
        for message in exc.messages:
            messages.error(request, message)
    else:
        messages.success(request, "Your ability scores are put back.")
    return redirect(_page_url(request, character))


@club_member_required
@require_GET
def history(request, club_slug, pk):
    """List every roll and every change of the scores, newest first."""
    character = _load(request, pk)
    entries = ability_scores.history(character)
    keys = ability_methods.ability_keys()
    for entry in entries:
        row = entry["row"]
        if entry["kind"] == "change":
            entry["old_method"] = ability_methods.BASE_LABELS.get(row.old_method, row.old_method)
            entry["new_method"] = ability_methods.BASE_LABELS.get(row.new_method, row.new_method)
            entry["scores"] = [
                (label, row.old_scores.get(key), row.new_scores.get(key))
                for key, _short, label in option_rules.ABILITIES
                if key in keys
            ]
    ctx = {
        "character": character,
        "club": request.club,
        "entries": entries,
        "abilities_url": _page_url(request, character),
    }
    return render(request, "character_build/abilities_history.html", ctx)
