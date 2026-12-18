"""Notices for answered reward requests: an in-app notice and an email.

G1, G2 and W1 call these helpers. No view calls them yet.
"""

from django.urls import reverse
from django.utils.formats import date_format

from ledger.coins import format_coins
from mail.builders import base_context, register_email_extra, render_email
from mail.models import EmailMessage
from mail.preferences import unsubscribe_extra, wants
from mail.service import queue_email
from play_sessions.core import to_club_local
from player_items.notices import decision_text, join_names, notify_decision

OUTCOMES = ("granted", "changed", "declined")

_SUBJECTS = {
    "granted": "your reward request was granted",
    "changed": "your reward request was granted with changes",
    "declined": "your reward request was declined",
}

register_email_extra("reward_request", unsubscribe_extra("reward_request"), order=900)


def session_label(reward_request):
    """Name the session of a request, or say it came from before joining the app."""
    session = reward_request.session
    if session is None:
        return "before joining the app"
    local = to_club_local(session.club, session.starts_at)
    return f"{session.title} ({date_format(local, 'j M Y')})"


def describe_given(*, coins=0, items=(), xp=0, points=0):
    """List what a grant gave. Zero parts are skipped. items holds (name, quantity)."""
    parts = []
    if coins:
        parts.append(format_coins(coins))
    for name, quantity in items:
        parts.append(name if quantity == 1 else f"{quantity} x {name}")
    if xp:
        parts.append(f"{xp} XP")
    if points:
        parts.append(f"{points} downtime point{'' if points == 1 else 's'}")
    return parts


def _subject(reward_request):
    return f"rewards from {session_label(reward_request)}"


def _names(reward_request):
    return [reward_request.character.name]


def granted_text(reward_request):
    return decision_text(_subject(reward_request), _names(reward_request), "granted")


def changed_text(reward_request, given):
    text = decision_text(_subject(reward_request), _names(reward_request), "granted with changes")
    if given:
        return f"{text} You got {join_names(given)}."
    return f"{text} Nothing was given."


def declined_text(reward_request, note):
    return decision_text(_subject(reward_request), _names(reward_request), "declined", note)


def notify_outcome(reward_request, outcome, text):
    """Write the in-app notice. Queue an email when the player wants notice emails."""
    if outcome not in OUTCOMES:
        raise ValueError(f"Unknown outcome: {outcome!r}")
    membership = reward_request.message.sender
    character = reward_request.character
    notice = notify_decision(membership, character, text)

    user = membership.user
    if not user.email or not wants(membership, "notice"):
        return notice

    club = membership.club
    subject = f"{club.name}: {_SUBJECTS[outcome]}"
    site_url = base_context(club, "reward_request")["site_url"]
    path = reverse("rewards:character_rewards", args=[club.slug, character.pk])
    context = {
        "subject": subject,
        "club": club,
        "membership": membership,
        "user": user,
        "text": text,
        "rewards_url": f"{site_url}{path}",
    }
    _, body, html = render_email("reward_request", "reward_request", context, club)
    queue_email(
        kind=EmailMessage.Kind.REWARD_REQUEST,
        to=user.email,
        club=club,
        subject=subject,
        text=body,
        html=html,
        user=user,
    )
    return notice
