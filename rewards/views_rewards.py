from django.contrib import messages
from django.core.paginator import Paginator
from django.http import Http404, HttpResponseBadRequest
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from accounts.permissions import club_member_required
from accounts.scoping import club_get_object_or_404
from player_characters.access import owns_character
from player_characters.life import can_act
from player_characters.models import Character

from . import marks, states
from .models import OutsideRewardsDismissal, RewardRequest

PAST_PER_PAGE = 20
STATE_LABELS = {
    states.OPEN: "Open",
    states.REQUESTED: "Requested",
    states.AWARDED: "Awarded",
    states.NOTHING: "Nothing to record",
}


def _own_character(request, pk):
    character = club_get_object_or_404(request, Character, pk=pk)
    if not owns_character(request.user, character):
        raise Http404
    return character


def _rewards_url(request, pk):
    return reverse("rewards:character_rewards", kwargs={"club_slug": request.club.slug, "pk": pk})


def _reward_rows(rewards):
    """One (key, label, state) per reward. Points are left out when downtime is off."""
    items = [
        (states.LOOT, "Loot", rewards.loot),
        (states.XP, "XP", rewards.xp),
        (states.POINTS, "Downtime points", rewards.points),
    ]
    return [
        {"key": key, "label": label, "state": value, "state_label": STATE_LABELS[value.state]}
        for key, label, value in items
        if value is not None
    ]


@club_member_required
def character_rewards(request, club_slug, pk):
    character = _own_character(request, pk)
    club = request.club
    sessions = states.played_sessions(club, [character.pk])[character.pk]
    top = sessions[0] if sessions and states.is_tracked(sessions[0]) else None
    past = sessions[1:] if top else sessions
    page = Paginator(past, PAST_PER_PAGE).get_page(request.GET.get("page"))
    pairs = [(character.pk, s.pk) for s in page.object_list]
    if top:
        pairs.append((character.pk, top.pk))
    found = states.states_for(club, pairs)

    top_block = None
    if top:
        rewards = found[(character.pk, top.pk)]
        top_block = {"session": top, "rewards": rewards, "rows": _reward_rows(rewards)}
    past_rows = []
    for session in page.object_list:
        rewards = found[(character.pk, session.pk)]
        past_rows.append({"session": session, "rows": _reward_rows(rewards)})

    show_before = not (
        OutsideRewardsDismissal.objects.filter(character=character).exists()
        or RewardRequest.objects.filter(character=character, session__isnull=True).exists()
    )
    return render(
        request,
        "rewards/character_rewards.html",
        {
            "character": character,
            "acting": can_act(character),
            "top": top_block,
            "past_rows": past_rows,
            "page": page,
            "show_before": show_before,
        },
    )


@club_member_required
@require_POST
def mark_nothing(request, club_slug, pk, session_pk):
    character = _own_character(request, pk)
    if not can_act(character):
        raise Http404
    sessions = states.played_sessions(request.club, [character.pk])[character.pk]
    session = next((s for s in sessions if s.pk == session_pk), None)
    if session is None:
        raise Http404
    reward = request.POST.get("reward", "")
    rewards = states.states_for(request.club, [(character.pk, session.pk)])[
        (character.pk, session.pk)
    ]
    open_keys = [row["key"] for row in _reward_rows(rewards) if row["state"].state == states.OPEN]
    if reward == "all":
        chosen = open_keys
    elif reward in (states.LOOT, states.XP, states.POINTS):
        if reward not in [row["key"] for row in _reward_rows(rewards)]:
            return HttpResponseBadRequest("That reward is not tracked.")
        chosen = [reward] if reward in open_keys else []
    else:
        return HttpResponseBadRequest("Unknown reward.")
    marks.mark_nothing(character, session, chosen, request.user)
    messages.success(request, f"Marked nothing to record for {session.title}.")
    return redirect(_rewards_url(request, character.pk))


@club_member_required
@require_POST
def outside_dismiss(request, club_slug, pk):
    character = _own_character(request, pk)
    if not can_act(character):
        raise Http404
    marks.dismiss_outside(character, request.user)
    messages.success(request, "Got it. We will not ask again.")
    return redirect(_rewards_url(request, character.pk))
