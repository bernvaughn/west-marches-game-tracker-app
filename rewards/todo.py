"""The two reward rows of the Ready card (stories U702 and U703).

One memo on the request holds the rows of every character the member owns, so
the number of queries is the same for one character or many.
"""

from datetime import timedelta

from django.db.models import Exists, OuterRef
from django.urls import reverse
from django.utils import timezone

from core.request_memo import memo
from player_characters import life
from player_characters.models import Character

from . import states
from .models import OutsideRewardsDismissal, RewardRequest

OUTSIDE_ROW_DAYS = 30
_MEMO_ATTR = "_wm_reward_rows"
_LABELS = {states.LOOT: "loot", states.XP: "XP", states.POINTS: "points"}


def _open_names(rewards):
    return ", ".join(
        _LABELS[key]
        for key, value in (
            (states.LOOT, rewards.loot),
            (states.XP, rewards.xp),
            (states.POINTS, rewards.points),
        )
        if value is not None and value.state == states.OPEN
    )


def _compute(request, club, membership, characters):
    """Return {character_id: [rows]} for the given characters."""
    ids = [c.pk for c in characters]
    if not ids:
        return {}
    flags = {
        row.pk: row
        for row in Character.objects.filter(pk__in=ids).annotate(
            dismissed=Exists(OutsideRewardsDismissal.objects.filter(character=OuterRef("pk"))),
            asked=Exists(
                RewardRequest.objects.filter(character=OuterRef("pk"), session__isnull=True)
            ),
        )
    }
    latest = {}
    for cid, sessions in states.played_sessions(club, ids).items():
        if sessions and states.is_tracked(sessions[0]):
            latest[cid] = sessions[0]
    rewards = states.states_for(club, [(cid, s.pk) for cid, s in latest.items()])

    result = {}
    for character in characters:
        rows = []
        session = latest.get(character.pk)
        current = rewards.get((character.pk, session.pk)) if session else None
        if current is not None and current.any_open:
            rows.append(
                {
                    "key": "rewards_session",
                    "label": f"Check your rewards from {session.title}",
                    "detail": "Open: " + _open_names(current),
                    "url": reverse(
                        "rewards:character_rewards",
                        kwargs={"club_slug": club.slug, "pk": character.pk},
                    ),
                    "done": False,
                }
            )
        flag = flags.get(character.pk)
        if (
            flag is not None
            and not flag.dismissed
            and not flag.asked
            and timezone.now() - flag.created < timedelta(days=OUTSIDE_ROW_DAYS)
        ):
            rows.append(
                {
                    "key": "rewards_outside",
                    "label": "Ask for items you earned before joining the app",
                    "detail": None,
                    "url": reverse(
                        "rewards:character_rewards",
                        kwargs={"club_slug": club.slug, "pk": character.pk},
                    )
                    + "#before",
                    "dismiss_url": reverse(
                        "rewards:outside_dismiss",
                        kwargs={"club_slug": club.slug, "pk": character.pk},
                    ),
                    "dismiss_label": "Not needed",
                    "done": False,
                }
            )
        result[character.pk] = rows
    return result


def reward_rows(request, club, character, membership):
    """Return the reward rows for ``character``. Empty for the dead or archived."""
    if membership is None or not life.can_act(character):
        return []
    if request is None:
        return _compute(request, club, membership, [character]).get(character.pk, [])
    key = (club.pk, membership.pk)
    stored = getattr(request, _MEMO_ATTR, None)
    if stored is None or stored[0] != key:
        from player_characters.selection import own_characters

        owned = memo(
            ("own_characters", club.pk, membership.pk), lambda: list(own_characters(request))
        )
        live = [c for c in owned if life.can_act(c)]
        stored = (key, _compute(request, club, membership, live))
        setattr(request, _MEMO_ATTR, stored)
    rows_by_character = stored[1]
    if character.pk not in rows_by_character:
        rows_by_character.update(_compute(request, club, membership, [character]))
    return list(rows_by_character[character.pk])
