"""The state of each reward for each character and session.

Every page reads this one module. It works out the state from records that already
exist, in a fixed number of queries for any number of (character, session) pairs.
"""

from dataclasses import dataclass
from functools import cached_property

from django.conf import settings
from django.db.models import Exists, OuterRef
from django.utils import timezone

from accounts.features import feature_enabled
from accounts.models import Message
from achievements.sources import STARTING_NOTES
from ledger.models import LedgerEntry
from play_sessions.core import to_club_local
from play_sessions.models import (
    PlaySession,
    SessionAttendance,
    SessionAward,
    SessionWrapup,
    WrapupXP,
)

from .models import RewardGrant, RewardMark, RewardRequest, SelfXP

OPEN = "open"
REQUESTED = "requested"
AWARDED = "awarded"
NOTHING = "nothing"

LOOT = RewardMark.Reward.LOOT
XP = RewardMark.Reward.XP
POINTS = RewardMark.Reward.POINTS

_ASK_FLAG = {LOOT: "ask_loot", XP: "ask_xp", POINTS: "ask_points"}


@dataclass(frozen=True)
class RewardState:
    state: str
    note: str = ""  # the decline note, when a GM declined the request
    request_id: int | None = None


@dataclass
class SessionRewards:
    character_id: int
    session: PlaySession
    loot: RewardState
    xp: RewardState
    points: RewardState | None  # None when the downtime feature is off

    @cached_property
    def any_open(self):
        states = (self.loot, self.xp, self.points)
        return any(s is not None and s.state == OPEN for s in states)


def is_tracked(session):
    """Sessions that start before the cut-off never get a rewards to-do row."""
    return session.starts_at >= settings.SESSION_REWARDS_START


def played_sessions(club, character_ids):
    """Return {character_id: [PlaySession, ...]} of past, played sessions, newest first."""
    ids = list(character_ids)
    result = {cid: [] for cid in ids}
    if not ids:
        return result
    rows = (
        SessionAttendance.objects.filter(
            character_id__in=ids,
            played=True,
            session__club=club,
            session__cancelled=False,
            session__starts_at__lte=timezone.now(),
        )
        .select_related("session")
        .order_by("-session__starts_at", "-session_id")
    )
    for row in rows:
        result[row.character_id].append(row.session)
    return result


def session_rows(session):
    """Return one SessionRewards per character who played the session, by name."""
    if session.cancelled or session.starts_at > timezone.now():
        return []
    attendance = list(
        SessionAttendance.objects.filter(session=session, played=True)
        .select_related("character")
        .order_by("character__name", "character_id")
    )
    states = states_for(session.club, [(a.character_id, session.pk) for a in attendance])
    return [states[(a.character_id, session.pk)] for a in attendance]


def _evidence(club, pairs, sessions):
    """Return {reward: set of (character_id, session_id)} that count as awarded."""
    session_ids = {sid for _, sid in pairs}
    character_ids = {cid for cid, _ in pairs}
    wanted = set(pairs)
    active = {
        "sessionwrapup__undone_at__isnull": True,
        "sessionwrapup__session_id__in": session_ids,
    }

    loot = set(
        SessionWrapup.ledger_entries.through.objects.filter(
            ledgerentry__character_id__in=character_ids, **active
        ).values_list("ledgerentry__character_id", "sessionwrapup__session_id")
    )
    points = set(
        SessionWrapup.point_entries.through.objects.filter(
            downtimepointentry__character_id__in=character_ids, **active
        ).values_list("downtimepointentry__character_id", "sessionwrapup__session_id")
    )
    xp = set(
        WrapupXP.objects.filter(
            amount__gt=0,
            wrapup__undone_at__isnull=True,
            wrapup__session_id__in=session_ids,
            character_id__in=character_ids,
        ).values_list("character_id", "wrapup__session_id")
    )
    points |= set(
        SessionAward.objects.filter(
            points__gt=0, session_id__in=session_ids, character_id__in=character_ids
        ).values_list("character_id", "session_id")
    )

    days = {}
    for session in sessions.values():
        days.setdefault(to_club_local(club, session.starts_at).date(), []).append(session.pk)
    awards = (
        LedgerEntry.objects.filter(
            club=club,
            kind=LedgerEntry.Kind.AWARD,
            character_id__in=character_ids,
            date__in=list(days),
        )
        .exclude(STARTING_NOTES)
        .values_list("character_id", "date")
    )
    for cid, day in awards:
        loot.update((cid, sid) for sid in days[day])

    grants = RewardGrant.objects.filter(
        undone_at__isnull=True,
        session_id__in=session_ids,
        character_id__in=character_ids,
    ).annotate(
        has_loot=Exists(
            RewardGrant.ledger_entries.through.objects.filter(rewardgrant_id=OuterRef("pk"))
        ),
        has_points=Exists(
            RewardGrant.point_entries.through.objects.filter(rewardgrant_id=OuterRef("pk"))
        ),
    )
    for g in grants:
        pair = (g.character_id, g.session_id)
        if g.has_loot:
            loot.add(pair)
        if g.has_points:
            points.add(pair)
        if g.xp > 0:
            xp.add(pair)
    xp |= set(
        SelfXP.objects.filter(
            amount__gt=0, session_id__in=session_ids, character_id__in=character_ids
        ).values_list("character_id", "session_id")
    )
    return {LOOT: loot & wanted, XP: xp & wanted, POINTS: points & wanted}


def states_for(club, pairs):
    """Return {(character_id, session_id): SessionRewards} for played pairs.

    The caller passes pairs the character played. Runs a fixed number of queries.
    """
    pairs = list(dict.fromkeys(pairs))
    if not pairs:
        return {}
    session_ids = {sid for _, sid in pairs}
    character_ids = {cid for cid, _ in pairs}
    sessions = {s.pk: s for s in PlaySession.objects.filter(club=club, pk__in=session_ids)}
    pairs = [p for p in pairs if p[1] in sessions]
    evidence = _evidence(club, pairs, sessions)

    requests = {}
    for req in (
        RewardRequest.objects.filter(session_id__in=session_ids, character_id__in=character_ids)
        .select_related("message")
        .order_by("-created", "-id")
    ):
        requests.setdefault((req.character_id, req.session_id), []).append(req)
    marks = set(
        RewardMark.objects.filter(
            session_id__in=session_ids, character_id__in=character_ids
        ).values_list("character_id", "session_id", "reward")
    )
    downtime = feature_enabled(club, "downtime")

    def state(pair, reward):
        if pair in evidence[reward]:
            return RewardState(AWARDED)
        asking = [r for r in requests.get(pair, []) if getattr(r, _ASK_FLAG[reward])]
        for req in asking:
            if req.message.status == Message.Status.OPEN:
                return RewardState(REQUESTED, request_id=req.pk)
        if (*pair, reward) in marks:
            return RewardState(NOTHING)
        if asking:
            req = asking[0]
            return RewardState(NOTHING, note=req.decline_note, request_id=req.pk)
        return RewardState(OPEN)

    result = {}
    for pair in pairs:
        result[pair] = SessionRewards(
            character_id=pair[0],
            session=sessions[pair[1]],
            loot=state(pair, LOOT),
            xp=state(pair, XP),
            points=state(pair, POINTS) if downtime else None,
        )
    return result
