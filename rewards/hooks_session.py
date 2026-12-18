"""The "Rewards" session section: who is missing loot, XP or points."""

from django.urls import reverse
from django.utils import timezone

from play_sessions import core
from player_characters.models import Character

from . import states

_BADGES = {
    states.OPEN: ("Open", "warning"),
    states.REQUESTED: ("Requested", "info"),
    states.AWARDED: ("Awarded", "success"),
    states.NOTHING: ("Nothing to record", "neutral"),
}


def _chip(club, label, reward):
    text, status = _BADGES[reward.state]
    url = None
    if reward.state == states.REQUESTED and reward.request_id:
        url = reverse("rewards:grant", args=[club.slug, reward.request_id])
    return {
        "label": label,
        "state": reward.state,
        "text": text,
        "status": status,
        "note": reward.note,
        "url": url,
    }


def _visible_fn(request, session):
    """Show to managers for a started, not cancelled session with played characters."""
    if not core.can_manage_sessions(request.user, request.club):
        return False
    if session.cancelled or session.starts_at > timezone.now():
        return False
    return session.attendance.filter(played=True).exists()


def _context_fn(request, session):
    club = request.club
    rows = states.session_rows(session)
    names = dict(
        Character.objects.filter(club=club, pk__in=[r.character_id for r in rows]).values_list(
            "pk", "name"
        )
    )
    result = []
    for row in rows:
        chips = [_chip(club, "Loot", row.loot), _chip(club, "XP", row.xp)]
        if row.points is not None:
            chips.append(_chip(club, "Points", row.points))
        result.append(
            {
                "name": names.get(row.character_id, ""),
                "character_url": reverse("characters:detail", args=[club.slug, row.character_id]),
                "chips": chips,
            }
        )
    return {"reward_rows": result}


def register():
    """Register the "Rewards" session section, right after "Wrap up"."""
    core.register_session_section(
        key="rewards",
        order=15,
        template="rewards/_session_section.html",
        context_fn=_context_fn,
        visible_fn=_visible_fn,
    )
