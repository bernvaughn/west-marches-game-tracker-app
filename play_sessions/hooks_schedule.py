"""Hooks for the schedule feature: navigation entries and session sections."""

from django.urls import reverse

from accounts import navigation
from accounts.apps import is_gm_or_admin

from . import core
from .services import can_cancel, can_uncancel, has_been_played


def _manage_context(request, session):
    """Build context for the Manage session section."""
    club = request.club
    if not core.can_manage_sessions(request.user, club):
        return {}

    return {
        "edit_url": reverse("play_sessions:session_edit", args=[club.slug, session.pk]),
        "cancel_url": reverse("play_sessions:session_cancel", args=[club.slug, session.pk]),
        "reason_url": reverse("play_sessions:session_cancel_reason", args=[club.slug, session.pk]),
        "confirm_url": reverse(
            "play_sessions:session_cancel_confirm", args=[club.slug, session.pk]
        ),
        "uncancel_url": reverse("play_sessions:session_uncancel", args=[club.slug, session.pk]),
        "can_cancel": can_cancel(session),
        "can_uncancel": can_uncancel(session),
        "played": has_been_played(session),
    }


def _manage_visible(request, session):
    return core.can_manage_sessions(request.user, request.club)


def register():
    nav = navigation.register
    nav(
        "sessions",
        "New session",
        "play_sessions:session_create",
        is_gm_or_admin,
        25,
        icon="calendar-plus",
    )

    core.register_session_section(
        "manage",
        order=90,
        template="play_sessions/_manage_section.html",
        context_fn=_manage_context,
        visible_fn=_manage_visible,
    )
