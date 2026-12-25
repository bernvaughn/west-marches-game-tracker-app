"""The notice every member gets when a club goal finishes (U1290)."""

from accounts.models import Membership
from ledger.coins import format_coins
from player_items.models import PlayerNotice
from player_items.notices import join_names

from .progress import goal_helpers, goal_needs
from .providers import helper_share


def _amounts(helper) -> str:
    parts = []
    if helper.coins:
        parts.append(format_coins(helper.coins))
    for item, quantity in helper.items:
        parts.append(f"{quantity} x {item.name}" if quantity != 1 else item.name)
    if helper.points:
        unit = "downtime point" if helper.points == 1 else "downtime points"
        parts.append(f"{helper.points} {unit}")
    return join_names(parts)


def finished_text(goal, opened) -> str:
    text = f"The club finished {goal.name}."
    helpers = goal_helpers(goal)
    if helpers:
        needs = goal_needs(goal)
        top = max(helpers, key=lambda h: helper_share(h, needs))
        text += f" Most given by {top.character.name} ({_amounts(top)})."
    names = [row.shop or row.quest or row.downtime_action or row.location for row in opened]
    if names:
        text += f" It opened: {', '.join(t.name for t in names)}."
    return text


def notify_goal_finished(goal, opened) -> None:
    """Write one notice for each current member. Call once, in the finishing transaction."""
    text = finished_text(goal, opened)
    members = Membership.objects.current().filter(club=goal.club)
    PlayerNotice.objects.bulk_create(
        PlayerNotice(
            membership=member,
            club=goal.club,
            character=None,
            kind=PlayerNotice.Kind.GENERIC,
            text=text,
        )
        for member in members
    )
