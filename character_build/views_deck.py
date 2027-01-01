"""The deck pages: one choice card at a time."""

import re
from functools import partial

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse

from accounts.permissions import club_member_required
from accounts.scoping import club_get_object_or_404
from character_options import effects as effect_rules
from player_characters import levelup, life, setup
from player_characters.access import can_edit_character, require_inventory_access
from player_characters.models import Character

from . import choices, deck, forms_corrections, option_cards, undo, views_choices
from .build import load_build
from .forms_choices import PartsForm
from .forms_deck import HandForm

_ORDER = {"done": 0, "open": 1, "aside": 2}
HAND_MAX = 8
PARTS_HINT = "Choose every part, then confirm."


def _parts_hint(blocks):
    for b in blocks:
        if b["parts_form"] and b["parts_form"].spread_message():
            return b["parts_form"].spread_message()
    return PARTS_HINT


def _url(request, name, character, *args):
    return reverse(f"character_build:{name}", args=[request.club.slug, character.pk, *args])


def _context(request, pk):
    character = club_get_object_or_404(request, Character, pk=pk)
    require_inventory_access(request.user, character)
    can_pick = choices.can_make_pick(request.user, character)
    if request.method == "POST" and not can_pick:
        raise PermissionDenied
    return character, can_pick


def _setup(request, character):
    """Return the set-up context, or an empty dict outside set-up."""
    if not (character.setup_open and can_edit_character(request.user, character)):
        return {}
    rows = setup.steps(character)
    following = setup._after(rows, "choices")
    return {
        "in_setup": True,
        "step_done": any(r.key == "choices" and r.done for r in rows),
        "setup_next_url": following.url if following else setup.hub_url(character),
        "setup_sheet_url": setup.sheet_url(character),
    }


def _run_next_url(request, character):
    """Return where a level-up run goes after the level choices, or None outside a run."""
    if character.setup_open or not can_edit_character(request.user, character):
        return None
    rows = levelup.steps(character)
    if not any(row.key == "level_choices" and row.done for row in rows):
        return None
    return levelup.next_url(request, character, "level_choices", rows=rows)


def _deck(character, without=None):
    """Return (state, cards in progress order): done, then open, then set aside.

    ``without`` is a feature pk whose saved picks the build leaves out (change mode).
    """
    state = load_build(character, without_feature=without)
    cards = deck.build_deck(character, build=state)
    return state, sorted(cards, key=lambda c: _ORDER[c.state])


def _find(cards, feature_pk):
    for position, card in enumerate(cards):
        if card.feature.pk == feature_pk:
            return position, card
    raise Http404


def _count_text(card):
    total = card.pick_count
    left = len(card.open_slots)
    if card.state == "done":
        return "Done"
    if total == 0 and card.pending_parts:
        return "Choose the parts"
    singular, plural = NOUNS.get(card.feature.choice_kind, ("option", "options"))
    noun = singular if left == 1 else plural
    if left < total:
        return f"Pick {left} more {noun}"
    return f"Pick {left} {noun}"


def _change_picks(state, current):
    """Return (slot, pick) for each saved pick on a card."""
    picks = [(s.slot, s.pick) for s in current.slots if s.pick is not None]
    parts = state.parts_slots.get(current.feature.pk)
    if parts is not None and not picks:
        picks.append((0, parts))
    return picks


def _pick_key(pick):
    """Return the form key of a saved pick."""
    return forms_corrections.pick_key(pick) or str(pick.weapon_id or "")


def _can_change(request, character, can_pick, state, current):
    """Return the saved picks when the player may change this card, else []."""
    if not can_pick or current.state != "done" or not current.feature.choice_kind:
        return []
    picks = _change_picks(state, current)
    if picks and all(undo.can_undo(request.user, character, p) for _, p in picks):
        return picks
    return []


def _segments(cards, position):
    return [
        {
            "state": "now" if i == position else ("todo" if c.state == "open" else c.state),
            "label": c.feature.name,
        }
        for i, c in enumerate(cards)
    ]


def _piles(request, character, state, cards):
    chosen = [
        f"{s.feature.name}: {choices.pick_text(s.feature, s.pick)}"
        for s in state.slots
        if s.pick is not None
    ]
    chosen += [
        f"{f.name}: {choices.pick_text(f, state.parts_slots[f.pk])}"
        for f in state.features
        if f.pk in state.parts_slots
    ]
    aside = [
        {"name": c.feature.name, "url": _url(request, "choices_card", character, c.feature.pk)}
        for c in cards
        if c.state == "aside"
    ]
    return {"chosen": chosen, "aside": aside}


def _header(request, character):
    return {
        "character": character,
        "club": request.club,
        "sheet_url": reverse(
            "characters:detail", kwargs={"club_slug": request.club.slug, "pk": character.pk}
        ),
        "long_url": _url(request, "choices", character),
    }


@club_member_required
def deck_start(request, club_slug, pk):
    """Go to the first open card, or to the end page."""
    character, _ = _context(request, pk)
    _, cards = _deck(character)
    for card in cards:
        if card.state == "open":
            return redirect(_url(request, "choices_card", character, card.feature.pk))
    return redirect(_url(request, "choices_done", character))


@club_member_required
def card(request, club_slug, pk, feature_pk):
    """Show one card (GET), or set it aside or put it back (POST)."""
    character, can_pick = _context(request, pk)
    state, cards = _deck(character)
    position, current = _find(cards, feature_pk)
    if request.method == "POST":
        membership = getattr(request, "membership", None)
        open_items, waiting_items = choices.split_pending(character, build=state)
        if "defer" in request.POST:
            for item in open_items:
                if item.feature.pk == feature_pk:
                    choices.defer_pick(character, item.feature, item.slot, membership)
            return redirect(_url(request, "choices_deck", character))
        if "restore" in request.POST:
            for item in waiting_items:
                if item.feature.pk == feature_pk:
                    choices.restore_pick(character, item.feature, item.slot)
            return redirect(_url(request, "choices_card", character, feature_pk))
        if "change" in request.POST:
            return redirect(_url(request, "choices_pick", character, feature_pk) + "?change=1")
        return HttpResponse("Unknown action.", status=400, content_type="text/plain")
    ctx = {
        **_header(request, character),
        "segments": _segments(cards, position),
        "position": position + 1,
        "total": len(cards),
        "card": current,
        "count_text": _count_text(current),
        "piles": _piles(request, character, state, cards),
        "back_url": (
            _url(request, "choices_card", character, cards[position - 1].feature.pk)
            if position > 0
            else ""
        ),
        "next_url": (
            _url(request, "choices_card", character, cards[position + 1].feature.pk)
            if position + 1 < len(cards)
            else ""
        ),
        "pick_url": _url(request, "choices_pick", character, feature_pk),
        "can_pick": can_pick,
        "can_change": bool(_can_change(request, character, can_pick, state, current)),
        "change_url": _url(request, "choices_pick", character, feature_pk) + "?change=1",
        "block_reason": "" if can_pick else life.act_block_reason(character),
        **_setup(request, character),
    }
    return render(request, "character_build/choices_deck.html", ctx)


class _HandError(Exception):
    """A confirm that saves nothing. Carries the messages and the HTTP status."""

    def __init__(self, messages, status=400):
        super().__init__(" ".join(messages))
        self.messages = list(messages)
        self.status = status


def _hand_options(character, current, state):
    """Return the option cards when the card shows as a hand, else None."""
    if (
        current.state != "open"
        or not current.feature.choice_kind
        or not current.open_slots
        or current.pending_parts
    ):
        return None
    options = option_cards.card_options(character, current, build=state)
    return options or None


def _hand_prefix(current):
    return views_choices._prefix(current.feature, current.open_slots[0].slot)


def _posted_slot(post, feature):
    """Return the slot number in the posted option name, or None."""
    pattern = re.compile(rf"pick-{feature.pk}-(\d+)-value")
    for name in post:
        match = pattern.fullmatch(name)
        if match:
            return int(match.group(1))
    return None


def _hand_blocks(character, state, current, keys, posted, previewing):
    """Return one block for each ticked option: its parts form and its preview."""
    feature = current.feature
    values = {
        a.key: a.value
        for a in choices.allowed_values(
            character, feature, slot=current.open_slots[0].slot, build=state
        )
    }
    blocks = []
    for key, item in zip(keys, current.open_slots, strict=False):
        value = values.get(key)
        if value is None:
            continue
        source = choices.effect_source(feature, value)
        effects = effect_rules.choice_effects(source.effects) if source else []
        prefix = views_choices._prefix(feature, item.slot)
        fresh = posted is not None and posted.get(f"{prefix}-parts-for", key) == key
        parts_form = PartsForm(
            effects,
            prefix,
            posted if fresh else None,
            views_choices._blocked(character, source, state),
        )
        preview = None
        if previewing:
            preview = views_choices._preview_block(
                character, state, feature, item.slot, value, source, parts_form
            )
        blocks.append(
            {
                "feature": feature,
                "slot": item.slot,
                "prefix": prefix,
                "key": key,
                "value": value,
                "name": "",
                "parts_form": parts_form,
                "preview": preview,
            }
        )
    return blocks


NOUNS = {
    "mastery": ("weapon", "weapons"),
    "feat": ("feat", "feats"),
    "skill": ("skill", "skills"),
    "expertise": ("skill", "skills"),
    "tool": ("tool", "tools"),
    "skill_tool": ("skill or tool", "skills and tools"),
    "subclass": ("subclass", "subclasses"),
    "option": ("option", "options"),
}
SHORT_NAME_MAX = 16
SHORT_LINE_MAX = 48


def _stack_context(kind, options, keys):
    """Return the stacks context: groups (two or more, else empty) and the search label."""
    short = {
        o.key: len(o.name) <= SHORT_NAME_MAX and len(o.plain_line) <= SHORT_LINE_MAX
        for o in options
    }

    def entry(option):
        return option, option.key in keys, short[option.key]

    groups = option_cards.group_options(kind, options)
    singular, noun = NOUNS.get(kind, ("option", "options"))
    return {
        "stacks": True,
        "groups": (
            [
                {
                    "key": key,
                    "label": label,
                    "id": f"stack-{key}",
                    "count": len(members),
                    "noun": singular if len(members) == 1 else noun,
                    "options": [entry(o) for o in members],
                }
                for key, label, members in groups
            ]
            if len(groups) >= 2
            else []
        ),
        "stack_options": [entry(o) for o in options],
        "stack_noun": noun,
        "search_label": f"Search {len(options)} {noun}",
        "picked": [o.name for o in options if o.key in keys],
    }


def _render_hand(
    request,
    character,
    state,
    cards,
    position,
    options,
    *,
    posted,
    status,
    previewing,
    errors,
    change=None,
):
    current = cards[position]
    feature = current.feature
    prefix = _hand_prefix(current)
    if posted is not None:
        keys = posted.getlist(f"{prefix}-value")
    else:
        keys = []
        keys = [_pick_key(p) for p in change or ()]
    keys = [k for k in keys if k in {o.key for o in options}]
    if posted is None:
        keys = keys[: len(current.open_slots)]
    note = posted.get(f"{prefix}-note", "") if posted is not None else ""
    if posted is None and change:
        notes = {p.note for p in change}
        note = notes.pop() if len(notes) == 1 else ""
    blocks = _hand_blocks(character, state, current, keys, posted, previewing or errors)
    names = {o.key: o.name for o in options}
    for block in blocks:
        block["name"] = names[block["key"]]
        block["anchor"] = f"slot-{feature.pk}-{block['slot']}"
    open_count = len(current.open_slots)
    chips = [
        {
            "slot": s.slot,
            "text": choices.pick_text(feature, s.pick),
            "can_undo": undo.can_undo(request.user, character, s.pick),
            "clear_url": _url(request, "choice_clear", character, feature.pk, s.slot),
        }
        for s in current.slots
        if s.pick is not None
    ]
    status_text = " ".join(b["preview"]["status_text"] for b in blocks if b["preview"])
    ctx = {
        "character": character,
        "club": request.club,
        "hand": True,
        "card": current,
        "position": position + 1,
        "total": len(cards),
        "segments": _segments(cards, position),
        "legend": f"{current.feature.name}: {_count_text(current)}",
        "input_type": "radio" if open_count == 1 else "checkbox",
        "pick_count": min(open_count, len(options)),
        "hand_options": [(o, o.key in keys) for o in options],
        "field_name": f"{prefix}-value",
        "note_name": f"{prefix}-note",
        "note": note,
        "change_mode": bool(change),
        "chips": chips,
        "blocks": blocks,
        "status_text": status_text,
        "errors": list(errors),
        "preview_key": f"{feature.pk}-{current.open_slots[0].slot}",
        "card_url": _url(request, "choices_card", character, feature.pk),
        "long_url": _url(request, "choices", character),
        "can_pick": True,
        "block_reason": "",
        "sheet_url": reverse(
            "characters:detail", kwargs={"club_slug": request.club.slug, "pk": character.pk}
        ),
    }
    if len(options) > HAND_MAX:
        ctx.update(_stack_context(feature.choice_kind, options, keys))
    return render(request, "character_build/choices_pick.html", ctx, status=status)


def _render_pick(
    request,
    character,
    can_pick,
    posted=None,
    status=200,
    previewing=(),
    errors=(),
    *,
    feature_pk,
    **long_page,
):
    """Render the pick page: a hand when the card fits one, else the form of the long page."""
    change = (posted if posted is not None else request.GET).get("change") == "1"
    saved = None
    if change:
        real_state, real_cards = _deck(character)
        _, real = _find(real_cards, feature_pk)
        if real.state != "done":
            return redirect(_url(request, "choices_pick", character, feature_pk))
        saved = [p for _, p in _can_change(request, character, can_pick, real_state, real)]
        if not saved:
            raise PermissionDenied
    state, cards = _deck(character, without=feature_pk if change else None)
    position, current = _find(cards, feature_pk)
    options = _hand_options(character, current, state) if can_pick else None
    if options is not None:
        return _render_hand(
            request,
            character,
            state,
            cards,
            position,
            options,
            posted=posted,
            status=status,
            previewing=previewing,
            errors=errors,
            change=saved,
        )
    extra = {
        "card": current,
        "position": position + 1,
        "total": len(cards),
        "card_url": _url(request, "choices_card", character, feature_pk),
        "long_url": _url(request, "choices", character),
    }
    return views_choices._render(
        request,
        character,
        can_pick,
        posted=posted,
        status=status,
        previewing=previewing,
        feature_pk=feature_pk,
        template="character_build/choices_pick.html",
        extra=extra,
        **long_page,
    )


def _save_hand(request, character, feature_pk, change=False):
    """Save every ticked card, each in its own open slot, all or none.

    In change mode the ticked cards replace every saved pick of the card.
    """
    membership = getattr(request, "membership", None)
    deck_url = _url(request, "choices_deck", character)
    saved = []
    try:
        with transaction.atomic():
            Character.objects.select_for_update().get(pk=character.pk)
            saved_picks = []
            if change:
                real_state, real_cards = _deck(character)
                _, real = _find(real_cards, feature_pk)
                if real.state != "done":
                    raise _HandError([views_choices.ALREADY_MADE], 409)
                saved_picks = [
                    p for _, p in _can_change(request, character, True, real_state, real)
                ]
                if not saved_picks:
                    raise PermissionDenied
            state, cards = _deck(character, without=feature_pk if change else None)
            position, current = _find(cards, feature_pk)
            options = _hand_options(character, current, state)
            if options is None:
                raise _HandError([views_choices.ALREADY_MADE], 409)
            feature = current.feature
            posted_slot = _posted_slot(request.POST, feature)
            if posted_slot is not None and posted_slot != current.open_slots[0].slot:
                raise _HandError([views_choices.ALREADY_MADE], 409)
            form = HandForm(request.POST, options, len(current.open_slots), _hand_prefix(current))
            if not form.is_valid():
                raise _HandError(form.errors)
            blocks = _hand_blocks(
                character, state, current, form.cleaned_keys(), request.POST, False
            )
            if change:
                if len(form.cleaned_keys()) != len(saved_picks):
                    raise _HandError([f"Pick {len(saved_picks)} cards."])
                old_keys = {_pick_key(p) for p in saved_picks}
                kept = {b["key"] for b in blocks if b["key"] in old_keys}
                if any(
                    b["parts_form"] and b["key"] not in kept and not b["parts_form"].complete()
                    for b in blocks
                ):
                    raise _HandError([_parts_hint(blocks)])
                picks = [
                    (b["value"], b["key"], None if b["key"] in kept else b["parts_form"].parts())
                    for b in blocks
                ]
                try:
                    done_picks = choices.replace_picks(
                        character, feature, picks, form.note, membership, key_of=_pick_key
                    )
                except ValidationError as exc:
                    raise _HandError(exc.messages) from exc
                except IntegrityError as exc:
                    raise _HandError([views_choices.ALREADY_MADE], 409) from exc
                saved = [f"{feature.name}: {choices.pick_text(feature, p)}" for p in done_picks]
                blocks = []
            elif any(b["parts_form"] and not b["parts_form"].complete() for b in blocks):
                raise _HandError([_parts_hint(blocks)])
            for block in blocks:
                try:
                    pick = choices.record_pick(
                        character,
                        feature,
                        block["slot"],
                        block["value"],
                        form.note,
                        membership,
                        parts=block["parts_form"].parts(),
                    )
                except ValidationError as exc:
                    raise _HandError(exc.messages) from exc
                except IntegrityError as exc:
                    raise _HandError([views_choices.ALREADY_MADE], 409) from exc
                saved.append(f"{feature.name}: {choices.pick_text(feature, pick)}")
            left = 0 if change else len(current.open_slots) - len(saved)
    except _HandError as exc:
        return _render_pick(
            request,
            character,
            True,
            posted=request.POST,
            status=exc.status,
            errors=exc.messages,
            feature_pk=feature_pk,
        )
    messages.success(request, "Saved " + "; ".join(saved) + ".")
    if left > 0:
        return redirect(_url(request, "choices_pick", character, feature_pk))
    return redirect(deck_url)


@club_member_required
def pick(request, club_slug, pk, feature_pk):
    """Make the picks of one card: a hand of option cards, or the forms of the long page."""
    character, can_pick = _context(request, pk)
    renderer = partial(_render_pick, feature_pk=feature_pk)
    if request.method != "POST":
        return renderer(request, character, can_pick)
    if request.POST.get("change") == "1" and "preview" in request.POST:
        key = views_choices._parse_key(request.POST.get("preview"))
        if key is None or key[0] != feature_pk:
            raise Http404
        return renderer(request, character, can_pick, posted=request.POST, previewing={key})
    for name in ("defer", "restore", "preview"):
        if name in request.POST:
            key = views_choices._parse_key(request.POST.get(name))
            if key is not None and key[0] != feature_pk:
                raise Http404
            return views_choices._move(request, character, can_pick, name, renderer=renderer)
    if request.POST.get("change") == "1":
        return _save_hand(request, character, feature_pk, change=True)
    state, cards = _deck(character)
    _, current = _find(cards, feature_pk)
    if _hand_options(character, current, state) is not None:
        return _save_hand(request, character, feature_pk)
    deck_url = _url(request, "choices_deck", character)
    response = views_choices._save(
        request, character, can_pick, fallback_url=deck_url, renderer=renderer
    )
    # Every redirect of the form path is a success. Go on through the deck, not past the summary.
    return redirect(deck_url) if response.status_code == 302 else response


@club_member_required
def done(request, club_slug, pk):
    """Show the summary: every pick, with a way to change it."""
    character, _ = _context(request, pk)
    state, cards = _deck(character)
    groups = []
    for current in cards:
        feature = current.feature
        picks = [(s.slot, s.pick) for s in current.slots if s.pick is not None]
        if not picks and feature.pk in state.parts_slots:
            picks = [(0, state.parts_slots[feature.pk])]
        rows = [
            {
                "text": choices.pick_text(feature, pick),
                "note": pick.note,
                "can_undo": undo.can_undo(request.user, character, pick),
                "clear_url": _url(request, "choice_clear", character, feature.pk, slot),
            }
            for slot, pick in picks
        ]
        if rows:
            groups.append({"name": feature.name, "rows": rows})

    def link(c):
        return {
            "name": c.feature.name,
            "url": _url(request, "choices_card", character, c.feature.pk),
        }

    ctx = {
        **_header(request, character),
        "groups": groups,
        "open_cards": [link(c) for c in cards if c.state == "open"],
        "aside_cards": [link(c) for c in cards if c.state == "aside"],
        "history_url": (
            _url(request, "choices_history", character)
            if choices.can_correct_pick(request.user, character)
            else ""
        ),
        **_setup(request, character),
        "run_next_url": _run_next_url(request, character),
    }
    return render(request, "character_build/choices_done.html", ctx)
