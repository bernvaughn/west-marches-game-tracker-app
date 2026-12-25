import re
from datetime import timedelta

from django.contrib import messages
from django.core.paginator import Paginator
from django.http import Http404, HttpResponse, HttpResponseBadRequest
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from accounts.htmx import is_htmx
from accounts.models import Message
from accounts.permissions import club_member_required
from accounts.scoping import club_get_object_or_404
from core.redirects import safe_next_url
from player_characters.access import owns_character
from player_characters.life import can_act
from player_characters.models import Character
from player_items.models import PlayerNotice

from . import marks, notices, states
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
    waiting = (
        RewardRequest.objects.filter(character=character, message__status=Message.Status.OPEN)
        .select_related("session__club", "message")
        .prefetch_related("lines__item")
        .order_by("created", "pk")
    )
    open_requests = [{"rr": req, "label": notices.session_label(req)} for req in waiting]
    return render(
        request,
        "rewards/character_rewards.html",
        {
            "open_requests": open_requests,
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
    if is_htmx(request):
        response = HttpResponse("")
        response["HX-Trigger"] = "todoChanged"
        return response
    target = safe_next_url(request, request.POST.get("next"))
    if target:
        return redirect(target)
    messages.success(request, "Got it. We will not ask again.")
    return redirect(_rewards_url(request, character.pk))


NOTICE_WINDOW = timedelta(seconds=60)
_ACHIEVEMENTS_RE = re.compile(r" earned \d+ achievements: ")


def moment_kind(notice):
    """Return "award", "achievement" or None from the notice text."""
    if notice.character_id is None:
        return None
    text = notice.text
    if (
        text.startswith("Your request for rewards from ")
        and " was granted" in text
        and "Nothing was given." not in text
    ):
        return "award"
    if (
        " earned an achievement: " in text
        or _ACHIEVEMENTS_RE.search(text)
        or (text.startswith(("A GM gave ", "A game master gave ")) and " an achievement: " in text)
    ):
        return "achievement"
    return None


def _window(notice):
    return notice.created - NOTICE_WINDOW, notice.created


def _award_cards(notice):
    from .models import RewardRequest

    low, high = _window(notice)
    reward_request = (
        RewardRequest.objects.filter(
            club=notice.club,
            character=notice.character,
            message__sender=notice.membership,
            decided_at__gte=low,
            decided_at__lte=high,
        )
        .order_by("-decided_at")
        .first()
    )
    if reward_request is None:
        return [], 0
    grant = reward_request.grants.filter(undone_at__isnull=True).first()
    cards, coins = [], 0
    if grant is not None:
        for entry in grant.ledger_entries.all():
            for line in entry.lines.select_related("item"):
                if line.item_id and line.quantity > 0:
                    cards.append({"item": line.item, "qty": line.quantity})
                if line.coins > 0:
                    coins += line.coins
        if grant.xp:
            cards.append({"name": "XP", "symbol": "⭐", "qty": grant.xp, "tier": "plain"})
        points = sum(e.delta for e in grant.point_entries.all() if e.delta > 0)
        if points:
            cards.append(
                {"name": "Downtime points", "symbol": "⏳", "qty": points, "tier": "plain"}
            )
    elif reward_request.wrapup_id:
        for line in reward_request.lines.select_related("item"):
            if line.item_id:
                cards.append({"item": line.item, "qty": line.quantity})
        coins = reward_request.coins
    return cards, coins


def _achievement_cards(notice):
    from achievements.models import CharacterAchievement

    low, high = _window(notice)
    rows = CharacterAchievement.objects.filter(
        character=notice.character, backfilled=False, created__gte=low, created__lte=high
    ).order_by("id")
    return [
        {"name": row.display_title, "symbol": "🏆", "tier": "glow", "qty": 1} for row in rows
    ], 0


def _moment(notice, kind):
    cards, coins = _award_cards(notice) if kind == "award" else _achievement_cards(notice)
    if not cards and not coins:
        cards = [{"name": notice.text, "symbol": "🎁", "tier": "plain", "qty": 1}]
    title = "Your reward" if kind == "award" else "Your achievement"
    return {
        "title": title,
        "character": notice.character,
        "cards": cards,
        "coins": coins,
        "icon": "🎁" if kind == "award" else "🏆",
    }


@club_member_required
@require_GET
def reward_moment(request, club_slug, pk):
    notice = club_get_object_or_404(request, PlayerNotice, pk=pk)
    if notice.membership.user_id != request.user.id:
        raise Http404
    kind = moment_kind(notice)
    if kind is None:
        raise Http404
    template = "rewards/_reward_moment.html" if is_htmx(request) else "rewards/reward_moment.html"
    return render(request, template, {"moment": _moment(notice, kind), "club": request.club})
