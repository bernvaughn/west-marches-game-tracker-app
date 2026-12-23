"""The deck pages: one choice card at a time."""

from functools import partial

from django.core.exceptions import PermissionDenied
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse

from accounts.permissions import club_member_required
from accounts.scoping import club_get_object_or_404
from player_characters import life
from player_characters.access import require_inventory_access
from player_characters.models import Character

from . import choices, deck, views_choices
from .build import load_build

_ORDER = {"done": 0, "open": 1, "aside": 2}


def _url(request, name, character, *args):
    return reverse(f"character_build:{name}", args=[request.club.slug, character.pk, *args])


def _context(request, pk):
    character = club_get_object_or_404(request, Character, pk=pk)
    require_inventory_access(request.user, character)
    can_pick = choices.can_make_pick(request.user, character)
    if request.method == "POST" and not can_pick:
        raise PermissionDenied
    return character, can_pick


def _deck(character):
    """Return (state, cards in progress order): done, then open, then set aside."""
    state = load_build(character)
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
    if left < total:
        return f"Pick {left} more"
    return f"Pick {left}"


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
        return HttpResponse("Unknown action.", status=400, content_type="text/plain")
    segments = [
        {
            "state": "now" if i == position else ("todo" if c.state == "open" else c.state),
            "label": c.feature.name,
        }
        for i, c in enumerate(cards)
    ]
    ctx = {
        **_header(request, character),
        "segments": segments,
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
        "block_reason": "" if can_pick else life.act_block_reason(character),
    }
    return render(request, "character_build/choices_deck.html", ctx)


@club_member_required
def pick(request, club_slug, pk, feature_pk):
    """Make the picks of one card with the forms of the long page."""
    character, can_pick = _context(request, pk)
    _, cards = _deck(character)
    position, current = _find(cards, feature_pk)
    extra = {
        "card": current,
        "position": position + 1,
        "total": len(cards),
        "card_url": _url(request, "choices_card", character, feature_pk),
        "long_url": _url(request, "choices", character),
    }
    renderer = partial(
        views_choices._render,
        feature_pk=feature_pk,
        template="character_build/choices_pick.html",
        extra=extra,
    )
    if request.method != "POST":
        return renderer(request, character, can_pick)
    for name in ("defer", "restore", "preview"):
        if name in request.POST:
            key = views_choices._parse_key(request.POST.get(name))
            if key is not None and key[0] != feature_pk:
                raise Http404
            return views_choices._move(request, character, can_pick, name, renderer=renderer)
    return views_choices._save(
        request,
        character,
        can_pick,
        fallback_url=_url(request, "choices_deck", character),
        renderer=renderer,
    )


@club_member_required
def done(request, club_slug, pk):
    """Show the end page."""
    character, _ = _context(request, pk)
    state, cards = _deck(character)
    piles = _piles(request, character, state, cards)
    ctx = {**_header(request, character), "piles": piles, "aside_count": len(piles["aside"])}
    return render(request, "character_build/choices_done.html", ctx)
