"""Session section and payout hooks for RSVP."""

from django.db.models.signals import post_save
from django.utils import timezone

from accounts.features import feature_toggled
from player_characters.models import Character

from . import core
from .hooks_attendance import manager_card_context
from .models import PlayerRSVP
from .rsvp_awards import on_character_created, on_feature_toggled, pay_all_due_rsvp_points
from .rsvp_forms import rsvp_answers
from .services_attendance import active_characters

# --- Session detail section --------------------------------------------------


def _rsvp_section_context(request, session):
    """Build context for the RSVP section template."""
    membership = getattr(request, "membership", None)
    if membership is None:
        return {
            "session": session,
            "my_answer": None,
            "locked": True,
            "cancelled": session.cancelled,
            "can_manage": False,
            "all_answers": {},
            "members": [],
        }

    # Get player's answer
    my_rsvp = PlayerRSVP.objects.filter(session=session, member=membership).first()
    my_answer = my_rsvp.answer if my_rsvp else None

    locked = session.starts_at <= timezone.now()
    cancelled = session.cancelled
    can_manage = core.can_manage_sessions(request.user, session.club)

    # For managers: get all members' answers grouped by answer, with their
    # active characters (same rule as Take attendance).
    all_answers = {}
    members = []
    if can_manage:
        from accounts import activity
        from accounts.models import Membership

        members = activity.mark(
            session.club,
            Membership.objects.for_club(session.club)
            .current()
            .select_related("user")
            .order_by("user__display_name", "user__email"),
        )
        owner_to_chars = {}
        for char in active_characters(session.club, session):
            owner_to_chars.setdefault(char.owner_id, []).append(char)
        for member in members:
            member.active_characters = owner_to_chars.get(member.id, [])

        answers_map = rsvp_answers(session, members)
        for member in members:
            answer = answers_map.get(member.id)
            all_answers.setdefault(answer, []).append(member)

    # Define answer groups for manager view (ordered: yes, maybe, no, None)
    answer_groups = [
        ("Yes", "yes"),
        ("Maybe", "maybe"),
        ("No", "no"),
        ("Not answered", None),
    ]

    ctx = {
        "session": session,
        "my_answer": my_answer,
        "locked": locked,
        "cancelled": cancelled,
        "can_manage": can_manage,
        "all_answers": all_answers,
        "members": members,
        "answer_groups": answer_groups,
    }

    if can_manage:
        # Take attendance URL, Bring buttons, Played line: shared with the card.
        ctx.update(manager_card_context(request, session))

    return ctx


def _rsvp_section_visible(request, session) -> bool:
    """Show for all members (managers always, players if they have membership)."""
    return True


def register():
    """Register the session section and points payout hooks.

    The "My Sessions" dashboard provider and its partial
    (``play_sessions/_dashboard_rsvps.html``) were removed in P20: the
    "Upcoming sessions" card now carries the inline Yes / Maybe / No RSVP
    buttons instead.
    """
    from mail.jobs import register_job

    register_job("rsvp_points", pay_all_due_rsvp_points)
    feature_toggled.connect(on_feature_toggled, dispatch_uid="play_sessions.pay_held_rsvp_points")
    post_save.connect(
        on_character_created,
        sender=Character,
        dispatch_uid="play_sessions.rsvp_points_new_character",
    )

    # Session detail section
    core.register_session_section(
        key="rsvp",
        order=20,
        template="play_sessions/_rsvp_section.html",
        context_fn=_rsvp_section_context,
        visible_fn=_rsvp_section_visible,
    )
