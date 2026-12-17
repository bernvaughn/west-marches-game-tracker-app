"""Hooks for the "Likely party" session section (U524)."""

from . import core
from .models import PlayerRSVP
from .services_lineup import party_lineup


def _visible(request, session):
    if session.cancelled or session.attendance.exists():
        return False
    return PlayerRSVP.objects.filter(session=session, answer=PlayerRSVP.Answer.YES).exists()


def _context(request, session):
    return {"lineup": party_lineup(session)}


def register():
    core.register_session_section(
        "lineup", 25, "play_sessions/_party_lineup.html", _context, visible_fn=_visible
    )
