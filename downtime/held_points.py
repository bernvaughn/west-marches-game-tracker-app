"""Pay held downtime points by a direct call when downtime is switched on."""

from django.db import transaction


def pay_all_held_points(club, by=None):
    """Pay every held RSVP, attendance and quest point for the club."""
    from play_sessions.awards import pay_held_attendance_points
    from play_sessions.rsvp_awards import pay_held_rsvp_points
    from quests.services import pay_held_quest_points

    with transaction.atomic():
        pay_held_rsvp_points(club)
        pay_held_attendance_points(club, by)
        pay_held_quest_points(club, by)


def turn_downtime_on(club, by=None):
    """Switch downtime on and pay held points. Return True if the switch changed."""
    from accounts.features import set_feature

    with transaction.atomic():
        changed = set_feature(club, "downtime", True)
        if changed:
            pay_all_held_points(club, by)
    return changed
