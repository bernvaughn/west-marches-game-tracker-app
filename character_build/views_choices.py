"""The page where a character's pending picks are made."""

import re

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse

from accounts.permissions import club_member_required
from accounts.scoping import club_get_object_or_404
from character_options.models import OptionFeature
from player_characters import life
from player_characters.access import require_inventory_access
from player_characters.models import Character

from . import choices
from .build import SOURCE_ORDER, _source, load_build, pending_choices
from .forms_choices import PickForm

ALREADY_MADE = "That choice is already made. A game master can change it."


def _prefix(feature, slot):
    return f"pick-{feature.pk}-{slot}"


def _card(state, character, item, form=None, posted=None, waiting=False):
    feature, slot = item.feature, item.slot
    allowed = choices.allowed_values(character, feature, slot=slot, build=state)
    kind, source = _source(feature)
    prefix = _prefix(feature, slot)
    if form is None:
        initial = None
        if posted is not None:
            initial = {
                "value": posted.get(f"{prefix}-value", ""),
                "note": posted.get(f"{prefix}-note", ""),
            }
        form = PickForm(
            allowed=allowed,
            kind=feature.choice_kind,
            prefix=prefix,
            initial=initial,
            use_required_attribute=False,
        )
    return {
        "feature": feature,
        "slot": slot,
        "number": slot + 1,
        "anchor": f"slot-{feature.pk}-{slot}",
        "key": f"{feature.pk}-{slot}",
        "summary": f"{_heading(feature, state)[2]} \u00b7 {feature.name}",
        "waiting": waiting,
        "source": source.name if source is not None else "",
        "form": form,
        "allowed": allowed,
        "show_descriptions": feature.choice_kind in ("option", "subclass"),
    }


def _ordered(state, items):
    return sorted(items, key=lambda i: (_heading(i.feature, state)[0], _sort(i)))


def _sort(item):
    f = item.feature
    return (f.level, SOURCE_ORDER[_source(f)[0]], f.sort_order, f.name, item.slot)


def _class_id(feature):
    if feature.character_class_id is not None:
        return feature.character_class_id
    if feature.subclass_id is not None:
        return feature.subclass.character_class_id
    return None


def _heading(feature, state):
    """Return (group key, anchor, heading) for a feature.

    A character with one class keeps ``Level N``. With more than one class, class and
    subclass features group by class level ("Wizard level 2"); species and background
    features group by total level.
    """
    if len(state.levels) > 1:
        class_id = _class_id(feature)
        for position, cl in enumerate(state.levels):
            if cl.character_class.pk == class_id:
                return (
                    (0, position, feature.level),
                    f"choices-class-{class_id}-level-{feature.level}",
                    f"{cl.character_class.name} level {feature.level}",
                )
        return (
            (1, 0, feature.level),
            f"choices-level-{feature.level}",
            f"Level {feature.level}",
        )
    return (
        (0, 0, feature.level),
        f"choices-level-{feature.level}",
        f"Level {feature.level}",
    )


def _render(request, character, can_pick, forms=None, posted=None, status=200):
    """Render the page. ``forms`` maps (feature pk, slot) to a bound form."""
    state = load_build(character)
    forms = forms or {}
    cards, waiting = [], []
    if can_pick:
        open_slots, waiting_slots = choices.split_pending(character, build=state)
        for item in _ordered(state, open_slots):
            form = forms.get((item.feature.pk, item.slot))
            cards.append(_card(state, character, item, form, posted))
        for item in _ordered(state, waiting_slots):
            form = forms.get((item.feature.pk, item.slot))
            waiting.append(_card(state, character, item, form, posted, waiting=True))
    levels = []
    for card in cards:
        _, anchor, heading = _heading(card["feature"], state)
        if not levels or levels[-1]["anchor"] != anchor:
            levels.append({"anchor": anchor, "heading": heading, "cards": []})
        levels[-1]["cards"].append(card)
    made = [
        {
            "slot": s.slot,
            "feature": s.feature,
            "pick": s.pick,
            "label": _heading(s.feature, state)[2],
        }
        for s in sorted(state.slots, key=_sort)
        if s.pick is not None
    ]
    ctx = {
        "character": character,
        "levels": levels,
        "made": made,
        "waiting": waiting,
        "has_inputs": any(c["allowed"] for c in cards + waiting),
        "can_pick": can_pick,
        "block_reason": "" if can_pick else life.act_block_reason(character),
        "sheet_url": reverse(
            "characters:detail", kwargs={"club_slug": request.club.slug, "pk": character.pk}
        ),
    }
    return render(request, "character_build/choices.html", ctx, status=status)


def _refuse(request, message, status):
    return HttpResponse(message, status=status, content_type="text/plain")


def _parse_key(raw):
    match = re.fullmatch(r"(\d+)-(\d+)", raw or "")
    return (int(match.group(1)), int(match.group(2))) if match else None


@club_member_required
def choose(request, club_slug, pk):
    """Show pending picks (GET) or save, defer or put back picks (POST)."""
    character = club_get_object_or_404(request, Character, pk=pk)
    require_inventory_access(request.user, character)
    can_pick = choices.can_make_pick(request.user, character)
    if request.method != "POST":
        return _render(request, character, can_pick)
    if not can_pick:
        raise PermissionDenied
    for name in ("defer", "restore"):
        if name in request.POST:
            return _move(request, character, can_pick, name)
    return _save(request, character, can_pick)


def _move(request, character, can_pick, name):
    key = _parse_key(request.POST.get(name))
    if key is None:
        return _refuse(request, "Bad request.", 400)
    feature = club_get_object_or_404(request, OptionFeature, pk=key[0])
    if key not in {(s.feature.pk, s.slot) for s in pending_choices(character)}:
        raise Http404
    if name == "defer":
        choices.defer_pick(character, feature, key[1], getattr(request, "membership", None))
    else:
        choices.restore_pick(character, feature, key[1])
    return _render(request, character, can_pick, posted=request.POST)


def _save(request, character, can_pick):
    membership = getattr(request, "membership", None)
    failed, conflicts, saved = {}, set(), []
    made_conflict = False
    with transaction.atomic():
        Character.objects.select_for_update().get(pk=character.pk)
        state = load_build(character)
        for s in state.slots:
            if s.pick is not None and request.POST.get(f"{_prefix(s.feature, s.slot)}-value"):
                made_conflict = True
        if made_conflict:
            messages.error(request, ALREADY_MADE)
        for item in _ordered(state, pending_choices(character, build=state)):
            feature, slot = item.feature, item.slot
            prefix = _prefix(feature, slot)
            if not request.POST.get(f"{prefix}-value", "").strip():
                continue
            allowed = choices.allowed_values(character, feature, slot=slot, build=state)
            if not allowed:
                continue
            form = PickForm(
                request.POST,
                allowed=allowed,
                kind=feature.choice_kind,
                prefix=prefix,
                use_required_attribute=False,
            )
            key = (feature.pk, slot)
            if not form.is_valid():
                failed[key] = form
                continue
            value = form.cleaned_value()
            try:
                with transaction.atomic():
                    choices.record_pick(
                        character, feature, slot, value, form.cleaned_data["note"], membership
                    )
            except ValidationError as exc:
                form.add_error(None, exc)
                failed[key] = form
            except IntegrityError:
                form.add_error(None, ALREADY_MADE)
                failed[key] = form
                conflicts.add(key)
            else:
                saved.append(f"{feature.name}: {_text(feature, value)}")
    if saved:
        messages.success(request, "Saved " + "; ".join(saved) + ".")
    if not failed and not made_conflict:
        if not saved:
            messages.info(request, "Nothing to save. Your open choices stay here.")
        return redirect(request.path)
    only_conflicts = set(failed) == conflicts
    status = 409 if only_conflicts else 400
    return _render(request, character, can_pick, forms=failed, posted=request.POST, status=status)


def _text(feature, value):
    return choices._value_text(feature, value)
