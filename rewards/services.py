from django.db import transaction

from accounts.models import Message
from ledger.coins import format_coins
from play_sessions.core import to_club_local

from .models import RewardRequest, RewardRequestLine

MAX_LINES = 20


def _line_text(item, text, quantity):
    if item is not None:
        return f"{quantity} x {item.name}"
    return f"{quantity} x {text} (not in the catalogue)"


def summary_text(
    character, session, *, lines, coins, ask_xp, xp, ask_points, points, ask_loot, source
):
    """Return the plain-text body of the request message, one fact per line."""
    if session is None:
        out = ["Rewards earned before joining the app"]
    else:
        day = to_club_local(character.club, session.starts_at).strftime("%d %b %Y").lstrip("0")
        out = [f"Rewards earned in play: {session.title} ({day})"]
    if ask_loot:
        parts = [_line_text(*line) for line in lines]
        if coins:
            parts.append(f"coins {format_coins(coins)}")
        out.append("Loot: " + ("; ".join(parts) if parts else "whatever the table got"))
    if ask_xp:
        out.append(f"XP: {xp}" if xp else "XP: whatever the table got")
    if ask_points:
        out.append(
            f"Downtime points: {points}" if points else "Downtime points: whatever the table got"
        )
    out.append(f"Where from: {source}")
    return "\n".join(out)


def create_request(
    character,
    membership,
    session,
    *,
    lines,
    coins,
    ask_xp,
    xp,
    ask_points,
    points,
    ask_loot,
    source,
):
    """Write the message and the request with its lines. Changes no inventory, coins or XP."""
    lines = list(lines)
    if len(lines) > MAX_LINES:
        raise ValueError(f"A request has at most {MAX_LINES} lines.")
    xp = xp if ask_xp else None
    points = points if ask_points else None
    body = summary_text(
        character,
        session,
        lines=lines,
        coins=coins,
        ask_xp=ask_xp,
        xp=xp,
        ask_points=ask_points,
        points=points,
        ask_loot=ask_loot,
        source=source,
    )
    with transaction.atomic():
        message = Message.objects.create(
            club=character.club,
            sender=membership,
            character=character,
            kind=Message.Kind.REWARD_REQUEST,
            status=Message.Status.OPEN,
            body=body,
        )
        reward_request = RewardRequest.objects.create(
            club=character.club,
            message=message,
            character=character,
            session=session,
            ask_loot=ask_loot,
            ask_xp=ask_xp,
            ask_points=ask_points,
            coins=coins,
            xp=xp,
            points=points,
            source=source,
        )
        RewardRequestLine.objects.bulk_create(
            RewardRequestLine(
                request=reward_request,
                item=item,
                text="" if item is not None else text,
                quantity=quantity,
            )
            for item, text, quantity in lines
        )
    return reward_request
