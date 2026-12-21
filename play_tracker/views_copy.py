"""The play copy page."""

import dataclasses

from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.http import require_GET

from accounts.permissions import club_member_required

from . import access, live, play_live
from . import state as state_mod
from .tabs import SPELLS, tab_for_box, tab_list
from .tracker import Tracker, spell_levels


@club_member_required
@require_GET
def play_copy(request, club_slug, copy_pk):
    copy = access.get_copy_or_404(request, copy_pk)
    tracker = Tracker.from_snapshot(copy.snapshot)
    state = state_mod.clean(copy.state, copy.snapshot)
    reference = live.shown_reference(tracker.reference, live.live_deltas(copy.snapshot, state))
    tools = live.picked_tools(copy.snapshot, state)
    if tools:
        reference.setdefault("tools", []).extend(tools)
    tracker = dataclasses.replace(tracker, reference=reference)
    levels, show_source = spell_levels(tracker)
    spell_boxes = [b for b in tracker.boxes if tab_for_box(b) == SPELLS]
    track_boxes = [b for b in tracker.boxes if tab_for_box(b) != SPELLS]
    tabs = tab_list(request, show_spells=bool(spell_boxes or levels))
    return render(
        request,
        "play_tracker/play_copy.html",
        {
            "copy": copy,
            "character": copy.character,
            "tracker": tracker,
            "state_rows": live.state_rows(copy.snapshot, state),
            "pick_rows": live.pick_rows(copy.snapshot, state),
            "box_picks": live.box_picks(copy.snapshot, state),
            "state": state,
            "spell_levels": levels,
            "spell_show_source": show_source,
            "spell_details": play_live.spell_details(copy, tracker),
            "feature_groups": play_live.feature_groups(copy, tracker),
            "items": play_live.items_context(copy.character, tracker.edition),
            "track_boxes": track_boxes,
            "spell_boxes": spell_boxes,
            "tabs": tabs,
            "active_tab": next(t["key"] for t in tabs if t["active"]),
            "left": {b.key: state_mod.left(state, b) for b in tracker.boxes},
            "can_track": access.can_track(request.user, copy),
            "sheet_url": reverse("characters:detail", args=[request.club.slug, copy.character_id]),
        },
    )
