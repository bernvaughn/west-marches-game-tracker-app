"""Hooks for session settings feature."""

from accounts import navigation
from accounts.apps import is_admin as is_admin_check
from play_sessions import core


def register():
    """Register nav entry and signal receiver for session settings."""
    # Nav entry in sessions group, order 60
    navigation.register(
        "sessions",
        "Session settings",
        "play_sessions:settings",
        is_admin_check,
        60,
        icon="gear-wide",
    )

    # Connect attendance_saved signal receiver
    from .awards import apply_attendance_awards, on_feature_toggled

    core.attendance_saved.connect(
        apply_attendance_awards, dispatch_uid="play_sessions.award_points"
    )

    # Pay held attendance points when downtime is switched back on.
    from accounts.features import feature_toggled

    feature_toggled.connect(
        on_feature_toggled, dispatch_uid="play_sessions.pay_held_attendance_points"
    )
