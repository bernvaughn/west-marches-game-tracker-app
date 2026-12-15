"""The page where a character's pending picks are made."""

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


def _card(state, character, item, form=None):
    feature, slot = item.feature, item.slot
    allowed = choices.allowed_values(character, feature, slot=slot, build=state)
    kind, source = _source(feature)
    if form is None:
        form = PickForm(allowed=allowed, kind=feature.choice_kind, prefix=_prefix(feature, slot))
    return {
        "feature": feature,
        "slot": slot,
        "number": slot + 1,
        "anchor": f"slot-{feature.pk}-{slot}",
        "source": source.name if source is not None else "",
        "form": form,
        "allowed": allowed,
        "show_descriptions": feature.choice_kind in ("option", "subclass"),
    }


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


def _render(request, character, can_pick, bound=None, status=200):
    """Render the page. ``bound`` is (feature pk, slot, form) for a failed card."""
    state = load_build(character)
    cards = []
    if can_pick:
        pending = pending_choices(character, build=state)
        for item in sorted(pending, key=lambda i: (_heading(i.feature, state)[0], _sort(i))):
            form = None
            if bound and (item.feature.pk, item.slot) == bound[:2]:
                form = bound[2]
            cards.append(_card(state, character, item, form))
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
        "can_pick": can_pick,
        "block_reason": "" if can_pick else life.act_block_reason(character),
        "sheet_url": reverse(
            "characters:detail", kwargs={"club_slug": request.club.slug, "pk": character.pk}
        ),
    }
    return render(request, "character_build/choices.html", ctx, status=status)


def _refuse(request, message, status):
    return HttpResponse(message, status=status, content_type="text/plain")


@club_member_required
def choose(request, club_slug, pk):
    """Show pending picks (GET) or save one (POST)."""
    character = club_get_object_or_404(request, Character, pk=pk)
    require_inventory_access(request.user, character)
    can_pick = choices.can_make_pick(request.user, character)
    if request.method != "POST":
        return _render(request, character, can_pick)
    if not can_pick:
        raise PermissionDenied
    try:
        feature_pk = int(request.POST.get("feature", ""))
        slot = int(request.POST.get("slot", ""))
    except ValueError:
        return _refuse(request, "Bad request.", 400)
    feature = club_get_object_or_404(request, OptionFeature, pk=feature_pk)
    membership = getattr(request, "membership", None)
    try:
        with transaction.atomic():
            Character.objects.select_for_update().get(pk=character.pk)
            state = load_build(character)
            item = next(
                (
                    s
                    for s in pending_choices(character, build=state)
                    if (s.feature.pk, s.slot) == (feature.pk, slot)
                ),
                None,
            )
            if item is None:
                if any(
                    s.pick is not None and (s.feature.pk, s.slot) == (feature.pk, slot)
                    for s in state.slots
                ):
                    return _refuse(request, ALREADY_MADE, 409)
                raise Http404
            allowed = choices.allowed_values(character, feature, slot=slot, build=state)
            form = PickForm(
                request.POST,
                allowed=allowed,
                kind=feature.choice_kind,
                prefix=_prefix(feature, slot),
            )
            if form.is_valid():
                try:
                    value = form.cleaned_value()
                    choices.record_pick(
                        character, feature, slot, value, form.cleaned_data["note"], membership
                    )
                except ValidationError as exc:
                    form.add_error(None, exc)
                else:
                    messages.success(request, f"Saved {feature.name}: {_text(feature, value)}.")
                    return redirect(request.path)
    except IntegrityError:
        return _refuse(request, ALREADY_MADE, 409)
    return _render(request, character, can_pick, (feature.pk, slot, form), status=400)


def _text(feature, value):
    return choices._value_text(feature, value)
