"""The page where a character's pending picks are made."""

import re

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.http import Http404, HttpResponse
from django.shortcuts import render
from django.urls import reverse

from accounts.permissions import club_member_required
from accounts.scoping import club_get_object_or_404
from character_options import effects as effect_rules
from character_options.models import OptionFeature
from items.models import Item
from player_characters import life, setup
from player_characters.access import require_inventory_access
from player_characters.models import Character
from player_characters.sheet import ability_modifier, format_modifier

from . import choices, numbers, undo
from .build import SOURCE_ORDER, PendingParts, _source, load_build
from .forms_choices import PartsForm, PickForm

ALREADY_MADE = (
    "That choice is already made. You can undo weapon mastery picks at any time. "
    "For other choices, you can undo your own pick for 24 hours. "
    "After that, your game master can change it."
)


def _prefix(feature, slot):
    return f"pick-{feature.pk}-{slot}"


def _item_value(state, item):
    """Return the picked value of a pending-parts item, or None."""
    pick = state.picks.get((item.feature.pk, item.slot))
    if pick is None:
        return None
    return {"feat": pick.feat, "option": pick.option}.get(item.feature.choice_kind)


def _posted_value(allowed, posted, prefix):
    key = (posted or {}).get(f"{prefix}-value", "")
    return next((a.value for a in allowed if a.key == key), None)


def _source_description(source):
    return getattr(source, "description", "") if source is not None else ""


def _pick_parts_form(effects, prefix, posted):
    # Effect IDs are local to each pick. Ignore parts carried over from another pick.
    selected = (posted or {}).get(f"{prefix}-value", "")
    if (posted or {}).get(f"{prefix}-parts-for", selected) != selected:
        posted = None
    return PartsForm(effects, prefix, posted)


def _number_text(target, value):
    if value is None:
        return "—"
    if target == "ability":
        return f"{value} ({format_modifier(ability_modifier(value))})"
    if target in ("skill", "save", "initiative", "spell_attack"):
        return format_modifier(value)
    return str(value)


def _preview_block(character, state, feature, slot, value, source, parts_form):
    grants = []
    if source is not None:
        grants = [
            effect_rules.describe(e) for e in source.effects if e.get("key") != effect_rules.CHOICE
        ]
    block = {
        "description": _source_description(source),
        "grants": grants,
        "rows": [],
        "errors": [],
        "hint": "",
        "status_text": "",
    }
    parts = {}
    if parts_form:
        if not parts_form.complete():
            if len(parts_form.rows) == 2:
                hint = "Choose both parts to see the result"
            else:
                hint = "Choose every part to see the result"
            block.update(hint=hint, status_text=hint)
            return block
        try:
            parts = numbers.validate_parts(character, source, parts_form.parts(), build=state)
        except ValidationError as exc:
            block.update(errors=exc.messages, status_text=" ".join(exc.messages))
            return block
        grants.append(choices.parts_text(parts, source))
    changes = numbers.preview(character, feature, slot, value, parts, build=state)
    block["rows"] = [
        (c.label, _number_text(c.target, c.before), _number_text(c.target, c.after))
        for c in changes
    ]
    if block["rows"]:
        label, before, after = block["rows"][0]
        status = f"{label} {before} to {after}."
        if len(changes) == 2:
            status += " 1 other number changes."
        elif len(changes) > 2:
            status += f" {len(changes) - 1} other numbers change."
    else:
        status = ". ".join(filter(None, [*grants, "None of your numbers change."]))
    block["status_text"] = status
    return block


def _card(
    state,
    character,
    item,
    count,
    form=None,
    posted=None,
    waiting=False,
    previewing=False,
    problems=(),
):
    feature, slot = item.feature, item.slot
    parts_only = isinstance(item, PendingParts)
    form_errors = form.errors if form is not None else None
    _, source = _source(feature)
    prefix = _prefix(feature, slot)
    pick = state.picks.get((feature.pk, slot)) if parts_only else None
    allowed = []
    value = None
    if parts_only:
        form = None
        value = _item_value(state, item)
        effect_source = item.source
    else:
        allowed = choices.allowed_values(character, feature, slot=slot, build=state)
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
        value = _posted_value(allowed, posted, prefix)
        effect_source = choices.effect_source(feature, value) if value is not None else None
    effects = effect_rules.choice_effects(effect_source.effects) if effect_source else []
    parts_form = _pick_parts_form(effects, prefix, posted) if effects else None
    preview = None
    if previewing and not form_errors and (parts_only or value is not None):
        preview = _preview_block(character, state, feature, slot, value, effect_source, parts_form)
        if problems:
            preview.update(errors=problems, status_text=" ".join(problems))
    return {
        "feature": feature,
        "slot": slot,
        "number": slot + 1,
        "count": count,
        "anchor": f"slot-{feature.pk}-{slot}",
        "key": f"{feature.pk}-{slot}",
        "summary": f"{_heading(feature, state)[2]} \u00b7 {feature.name}",
        "waiting": waiting,
        "source": source.name if source is not None else "",
        "form": form,
        "form_errors": form_errors,
        "parts_value": (posted or {}).get(f"{prefix}-value", ""),
        "allowed": allowed,
        "show_descriptions": feature.choice_kind in ("option", "subclass"),
        "parts_only": parts_only,
        "picked_text": choices.pick_text(feature, pick) if pick is not None else "",
        "parts_form": parts_form,
        "preview": preview,
        "open_details": previewing or bool(problems) or bool(form_errors),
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


def _render(
    request,
    character,
    can_pick,
    forms=None,
    posted=None,
    status=200,
    previewing=(),
    problems=None,
):
    """Render the page. ``forms`` maps (feature pk, slot) to a bound form.

    ``previewing`` holds the keys of cards shown in preview state.
    ``problems`` maps a key to error messages for a card with no form.
    """
    state = load_build(character)
    counts = {(s.feature.pk, s.slot): s.count for s in state.slots}
    forms = forms or {}
    problems = problems or {}
    cards, waiting = [], []
    if can_pick:
        open_slots, waiting_slots = choices.split_pending(character, build=state)
        for item, bucket, is_waiting in (
            *((i, cards, False) for i in _ordered(state, open_slots)),
            *((i, waiting, True) for i in _ordered(state, waiting_slots)),
        ):
            key = (item.feature.pk, item.slot)
            bucket.append(
                _card(
                    state,
                    character,
                    item,
                    counts.get(key, 0),
                    forms.get(key),
                    posted,
                    waiting=is_waiting,
                    previewing=key in previewing,
                    problems=problems.get(key, ()),
                )
            )
    levels = []
    for card in cards:
        _, anchor, heading = _heading(card["feature"], state)
        if not levels or levels[-1]["anchor"] != anchor:
            levels.append({"anchor": anchor, "heading": heading, "cards": []})
        levels[-1]["cards"].append(card)
    rows = [(s.feature, s.slot, s.pick) for s in state.slots if s.pick is not None]
    rows += [(f, 0, state.parts_slots[f.pk]) for f in state.features if f.pk in state.parts_slots]
    rows.sort(
        key=lambda r: (r[0].level, SOURCE_ORDER[_source(r[0])[0]], r[0].sort_order, r[0].name, r[1])
    )
    made = [
        {
            "slot": slot,
            "count": counts.get((feature.pk, slot), 0),
            "feature": feature,
            "pick": pick,
            "text": choices.pick_text(feature, pick),
            "label": _heading(feature, state)[2],
            "can_undo": undo.can_undo(request.user, character, pick),
        }
        for feature, slot, pick in rows
    ]
    error_summary = [
        (f"{c['feature'].name}: fix this choice.", f"#{c['anchor']}")
        for c in cards + waiting
        if c["form_errors"] or (c["feature"].pk, c["slot"]) in problems
    ]
    ctx = {
        "character": character,
        "club": request.club,
        "error_summary": error_summary if len(error_summary) >= 2 else [],
        "error_summary_heading": f"Fix {len(error_summary)} problems to save your choices.",
        "levels": levels,
        "made": made,
        "waiting": waiting,
        "has_inputs": any(c["allowed"] or c["parts_only"] for c in cards + waiting),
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
    for name in ("defer", "restore", "preview"):
        if name in request.POST:
            return _move(request, character, can_pick, name)
    return _save(request, character, can_pick)


def _move(request, character, can_pick, name):
    key = _parse_key(request.POST.get(name))
    if key is None:
        return _refuse(
            request,
            "That choice was not found. Open the choices page again and try once more.",
            400,
        )
    feature = club_get_object_or_404(request, OptionFeature, pk=key[0])
    state = load_build(character)
    open_slots, waiting_slots = choices.split_pending(character, build=state)
    keys = {(s.feature.pk, s.slot) for s in (*open_slots, *waiting_slots)}
    if key not in keys:
        raise Http404
    if name == "preview":
        return _render(request, character, can_pick, posted=request.POST, previewing={key})
    if name == "defer":
        choices.defer_pick(character, feature, key[1], getattr(request, "membership", None))
    else:
        choices.restore_pick(character, feature, key[1])
    return _render(request, character, can_pick, posted=request.POST)


def _save(request, character, can_pick):
    membership = getattr(request, "membership", None)
    failed, problems, conflicts, saved = {}, {}, set(), []
    made_conflict = False
    with transaction.atomic():
        Character.objects.select_for_update().get(pk=character.pk)
        state = load_build(character)
        for s in state.slots:
            if s.pick is not None and request.POST.get(f"{_prefix(s.feature, s.slot)}-value"):
                made_conflict = True
        if made_conflict:
            messages.error(request, ALREADY_MADE)
        open_slots, waiting_slots = choices.split_pending(character, build=state)
        for item in _ordered(state, [*open_slots, *waiting_slots]):
            feature, slot = item.feature, item.slot
            prefix = _prefix(feature, slot)
            key = (feature.pk, slot)
            if isinstance(item, PendingParts):
                _save_parts(request, character, state, item, membership, saved, problems)
                continue
            posted_key = request.POST.get(f"{prefix}-value", "").strip()
            if not posted_key:
                continue
            allowed = choices.allowed_values(character, feature, slot=slot, build=state)
            if not allowed and feature.choice_kind != "mastery":
                continue
            form = PickForm(
                request.POST,
                allowed=allowed,
                kind=feature.choice_kind,
                prefix=prefix,
                use_required_attribute=False,
            )
            if not form.is_valid():
                if (
                    feature.choice_kind == "mastery"
                    and form.has_error("value", "invalid_choice")
                    and re.fullmatch(r"[0-9]{1,19}", posted_key)
                ):
                    # A newer pick can remove a weapon from a previously rendered select.
                    weapon = Item.objects.for_club(character.club).filter(pk=posted_key).first()
                    if weapon is not None:
                        try:
                            choices.validate_pick(character, feature, slot, weapon, build=state)
                        except ValidationError as exc:
                            form.errors.pop("value")
                            form.add_error("value", exc)
                failed[key] = form
                continue
            value = form.cleaned_value()
            source = choices.effect_source(feature, value)
            effects = effect_rules.choice_effects(source.effects) if source else []
            parts_form = _pick_parts_form(effects, prefix, request.POST)
            if parts_form and not parts_form.complete():
                failed[key] = form
                continue
            parts = parts_form.parts()
            try:
                with transaction.atomic():
                    pick = choices.record_pick(
                        character,
                        feature,
                        slot,
                        value,
                        form.cleaned_data["note"],
                        membership,
                        parts=parts,
                    )
            except ValidationError as exc:
                form.add_error(None, exc)
                failed[key] = form
            except IntegrityError:
                form.add_error(None, ALREADY_MADE)
                failed[key] = form
                conflicts.add(key)
            else:
                saved.append(f"{feature.name}: {choices.pick_text(feature, pick)}")
    if saved:
        messages.success(request, "Saved " + "; ".join(saved) + ".")
    if not failed and not problems and not made_conflict:
        response = setup.redirect_after_save(request, character, "choices", request.path)
        if not saved and response.url == request.path:
            messages.info(request, "Nothing to save. Your open choices stay here.")
        return response
    only_conflicts = set(failed) == conflicts and not problems
    status = 409 if only_conflicts else 400
    previewing = {k for k in (*failed, *problems) if k not in conflicts}
    return _render(
        request,
        character,
        can_pick,
        forms=failed,
        posted=request.POST,
        status=status,
        previewing=previewing,
        problems=problems,
    )


def _save_parts(request, character, state, item, membership, saved, problems):
    """Save the parts of a pending-parts card. Nothing is saved when no part is chosen."""
    feature, slot = item.feature, item.slot
    effects = effect_rules.choice_effects(item.source.effects)
    parts_form = PartsForm(effects, _prefix(feature, slot), request.POST)
    parts = parts_form.parts()
    if not parts:
        return
    if not parts_form.complete():
        problems[(feature.pk, slot)] = ()
        return
    pick = state.picks.get((feature.pk, slot))
    value = _item_value(state, item)
    try:
        with transaction.atomic():
            done = choices.record_pick(
                character,
                feature,
                slot,
                value,
                pick.note if pick is not None else "",
                membership,
                parts=parts,
            )
    except ValidationError as exc:
        problems[(feature.pk, slot)] = exc.messages
    else:
        saved.append(f"{feature.name}: {choices.pick_text(feature, done)}")
