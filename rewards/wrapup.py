"""Open reward requests on the wrap-up screen."""

from django.utils import timezone

from accounts.models import Message
from ledger.services import Line
from play_sessions.models import SessionAttendance
from play_sessions.tables import table_characters
from play_sessions.wrapup import WrapupError
from rewards.models import RewardRequest
from rewards.notices import granted_text, notify_outcome


def open_requests(session, table=None):
    """Open requests for this session from characters who played, lines prefetched.

    With a table, only requests from characters who played at that table.
    """
    if table is not None:
        played = table_characters(table).values("pk")
    else:
        played = SessionAttendance.objects.filter(session=session, played=True).values(
            "character_id"
        )
    return list(
        RewardRequest.objects.filter(
            session=session, message__status=Message.Status.OPEN, character_id__in=played
        )
        .select_related("character", "message")
        .prefetch_related("lines__item")
        .order_by("character__name", "created")
    )


def ticked_pks(post):
    """Request ids ticked in a POST. Values that are not numbers are skipped."""
    return [int(v) for v in post.getlist("reward_request") if v.isdigit()]


def _locked(request_pks, session):
    pks = set(request_pks)
    found = {
        r.pk: r
        for r in RewardRequest.objects.select_for_update()
        .filter(pk__in=pks)
        .select_related("character", "message")
        .prefetch_related("lines__item")
    }
    ordered = []
    for pk in sorted(pks):
        req = found.get(pk)
        if req is None or req.club_id != session.club_id or req.session_id != session.pk:
            raise WrapupError("A reward request does not belong to this session.")
        ordered.append(req)
    return ordered


def merge_into(data, request_pks, session, table=None):
    """Add each ticked request's items and coins to the wrap-up loot. Return the requests."""
    if not request_pks:
        return []
    requests = _locked(request_pks, session)
    if data.played:
        played = {c.pk for c, did in data.played.items() if did}
    elif table is not None:
        played = set(table_characters(table).values_list("pk", flat=True))
    else:
        played = set(
            SessionAttendance.objects.filter(session=session, played=True).values_list(
                "character_id", flat=True
            )
        )
    by_pk = {c.pk: c for c in data.played}
    for req in requests:
        name = req.character.name
        if req.message.status != Message.Status.OPEN:
            raise WrapupError(f"{name}'s request was already answered. Reload the page.")
        if req.character_id not in played:
            where = "at this table" if table is not None else "this session"
            raise WrapupError(f"{name} did not play {where}.")
        lines = [
            Line(item=line.item, quantity=line.quantity) for line in req.lines.all() if line.item_id
        ]
        if req.coins > 0:
            lines.append(Line(coins=req.coins))
        if lines:
            character = by_pk.get(req.character_id, req.character)
            data.loot.setdefault(character, []).extend(lines)
    return requests


def mark_handled(request_pks, wrapup, by):
    """Mark the requests Handled by this wrap-up and tell each player."""
    if not request_pks:
        return []
    requests = _locked(request_pks, wrapup.session)
    for req in requests:
        if req.message.status != Message.Status.OPEN:
            raise WrapupError(f"{req.character.name}'s request was already answered.")
        req.message.status = Message.Status.HANDLED
        req.message.save(update_fields=["status"])
        req.wrapup = wrapup
        req.decided_by = by
        req.decided_at = timezone.now()
        req.save(update_fields=["wrapup", "decided_by", "decided_at"])
        notify_outcome(req, "granted", granted_text(req))
    return requests


def reopen_for(wrapup):
    """Put requests handled by this wrap-up back to Open. Return how many."""
    requests = list(
        RewardRequest.objects.select_for_update()
        .filter(wrapup=wrapup, message__status=Message.Status.HANDLED)
        .select_related("message")
    )
    for req in requests:
        req.message.status = Message.Status.OPEN
        req.message.save(update_fields=["status"])
        req.wrapup = None
        req.decided_by = None
        req.decided_at = None
        req.save(update_fields=["wrapup", "decided_by", "decided_at"])
    return len(requests)
