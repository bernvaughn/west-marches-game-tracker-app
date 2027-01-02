"""Grant a reward request: write the ledger, points and XP, and record the grant."""

from django.db import IntegrityError, transaction
from django.db.models import F
from django.db.models.functions import Coalesce
from django.utils import timezone

from accounts.features import feature_enabled
from accounts.models import Message
from downtime.services import DowntimeError, InsufficientPoints
from downtime.services import award as award_points
from ledger.services import InsufficientFunds, Line, record, record_many
from play_sessions import tables
from play_sessions.core import club_today
from player_characters.models import Character
from player_items.models import PlayerNotice

from . import notices
from .models import RewardGrant

EMPTY_GRANT = "Give at least one thing, or decline the request."
ALREADY_ANSWERED = "This request was already answered."


class GrantError(Exception):
    pass


class GrantNotUndoable(GrantError):
    pass


def _validate(reward_request, lines, coins, xp, points):
    club = reward_request.club
    if min(coins, xp, points) < 0:
        raise GrantError("Amounts cannot be negative.")
    for line in lines:
        if line.quantity < 1:
            raise GrantError("Each item needs a quantity of at least 1.")
        if line.item.club_id != club.pk:
            raise GrantError("That item is not in this club.")
    if points and not feature_enabled(club, "downtime"):
        raise GrantError("Downtime points are off for this club.")
    if not (lines or coins or xp or points):
        raise GrantError(EMPTY_GRANT)


def _ask_met(reward_request, lines, coins, xp, points):
    """True when the grant matches the ask. A blank XP or points ask takes any amount."""
    asked = list(reward_request.lines.all())
    if any(line.item_id is None for line in asked):
        return False
    if coins != reward_request.coins:
        return False
    if {(line.item_id, line.quantity) for line in asked} != {
        (line.item.pk, line.quantity) for line in lines
    } or len(asked) != len(lines):
        return False

    def amount_met(ask, wanted, given):
        if not ask:
            return given == 0
        return given > 0 if wanted is None else given == wanted

    return amount_met(reward_request.ask_xp, reward_request.xp, xp) and amount_met(
        reward_request.ask_points, reward_request.points, points
    )


def grant_request(reward_request, *, by, lines, coins, xp, points, note, date):
    """Give what the game master chose for an open request. Returns the RewardGrant."""
    lines = list(lines)
    _validate(reward_request, lines, coins, xp, points)
    try:
        with transaction.atomic():
            message = Message.objects.select_for_update().get(pk=reward_request.message_id)
            if message.status != Message.Status.OPEN:
                raise GrantError(ALREADY_ANSWERED)
            if reward_request.grants.filter(undone_at__isnull=True).exists():
                raise GrantError(ALREADY_ANSWERED)
            character = reward_request.character
            club = reward_request.club
            grant = RewardGrant.objects.create(
                request=reward_request,
                character=character,
                session=reward_request.session,
                xp=xp,
                note=note,
                created_by=by,
            )
            if coins or lines:
                entry = record(
                    character,
                    "award",
                    lines + ([Line(coins=coins)] if coins else []),
                    note=note,
                    date=date,
                    actor=by,
                    source_message=message,
                )
                grant.ledger_entries.add(entry)
            if points:
                try:
                    entries = award_points(
                        character,
                        points,
                        note=note,
                        date=date,
                        by=by,
                        kind="award",
                        source=f"reward_grant:{grant.pk}",
                        club=club,
                    )
                except DowntimeError as exc:
                    raise GrantError(str(exc)) from exc
                grant.point_entries.add(*entries)
            if xp:
                Character.objects.filter(pk=character.pk).update(xp=Coalesce(F("xp"), 0) + xp)

            Message.objects.filter(pk=message.pk).update(status=Message.Status.HANDLED)
            reward_request.decided_by = by
            reward_request.decided_at = timezone.now()
            reward_request.save(update_fields=["decided_by", "decided_at"])

            if _ask_met(reward_request, lines, coins, xp, points):
                outcome, text = "granted", notices.granted_text(reward_request)
            else:
                given = notices.describe_given(
                    coins=coins,
                    items=[(line.item.name, line.quantity) for line in lines],
                    xp=xp,
                    points=points,
                )
                outcome, text = "changed", notices.changed_text(reward_request, given)
            grant.notice = notices.notify_outcome(reward_request, outcome, text)
            grant.save(update_fields=["notice"])
    except IntegrityError as exc:
        raise GrantError(ALREADY_ANSWERED) from exc
    return grant


def undo_grant(grant, by):
    """Reverse a grant and open the request again."""
    with transaction.atomic():
        grant = RewardGrant.objects.select_for_update().get(pk=grant.pk)
        if grant.undone_at is not None:
            raise GrantNotUndoable("This grant is already undone.")
        reward_request = grant.request
        club = reward_request.club
        character = Character.objects.select_for_update().get(pk=grant.character_id)
        if grant.xp and (character.xp or 0) < grant.xp:
            raise GrantNotUndoable(f"{character.name} has less XP than this grant gave.")

        label = notices.session_label(reward_request)
        specs = []
        for entry in grant.ledger_entries.prefetch_related("lines__item").order_by("id"):
            reversal = []
            for line in entry.lines.all():
                if line.coins:
                    reversal.append(Line(coins=-line.coins))
                if line.item and line.quantity:
                    reversal.append(Line(item=line.item, quantity=-line.quantity))
            if reversal:
                specs.append(
                    {
                        "kind": "reversal",
                        "date": club_today(club),
                        "actor": by,
                        "club": club,
                        "character": entry.character,
                        "lines": reversal,
                        "reverses": entry,
                        "note": f"Undo reward grant: {label}",
                    }
                )
        if specs:
            try:
                record_many(specs=specs)
            except InsufficientFunds as exc:
                raise GrantNotUndoable(str(exc)) from exc

        for entry in grant.point_entries.order_by("id"):
            try:
                award_points(
                    character,
                    -entry.delta,
                    kind="remove",
                    by=by,
                    source=f"reward_grant:{grant.pk}",
                    club=club,
                )
            except InsufficientPoints as exc:
                raise GrantNotUndoable(str(exc)) from exc

        if grant.xp:
            Character.objects.filter(pk=character.pk).update(xp=F("xp") - grant.xp)

        if grant.notice_id:
            PlayerNotice.objects.filter(pk=grant.notice_id).delete()
            grant.notice = None
        grant.undone_at = timezone.now()
        grant.undone_by = by
        grant.save(update_fields=["undone_at", "undone_by"])
        Message.objects.filter(pk=reward_request.message_id).update(status=Message.Status.OPEN)
        reward_request.decided_by = None
        reward_request.decided_at = None
        reward_request.save(update_fields=["decided_by", "decided_at"])
    return grant


def _join(values, unit):
    values = sorted(values)
    if not values:
        return ""
    return " or ".join(str(v) for v in values) + f" {unit}"


def wrapup_hint(reward_request):
    """Say what the table got at the wrap-up, for a request that asked for any amount."""
    session = reward_request.session
    if session is None:
        return {"xp": "", "points": ""}
    table = tables.seat_of(reward_request.character, session) or tables.default_table(session)
    wrapup = tables.table_wrapup(table)
    hints = {"xp": "", "points": ""}
    if wrapup is None:
        return hints
    if reward_request.ask_xp and reward_request.xp is None:
        amounts = {x.amount for x in wrapup.xp_awards.all()}
        if amounts:
            hints["xp"] = f"At the wrap-up the table got {_join(amounts, 'XP')}."
    if reward_request.ask_points and reward_request.points is None:
        deltas = {e.delta for e in wrapup.point_entries.all() if e.delta > 0}
        if deltas:
            hints["points"] = f"At the wrap-up the table got {_join(deltas, 'points')}."
    return hints
