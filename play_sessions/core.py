"""Core contract for the play_sessions app.

Exports timezone helpers, permission checks, the section registry,
the attendance_saved signal, feature list, and auto-discovery.
"""

import importlib
import importlib.util
from datetime import UTC, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.conf import settings
from django.dispatch import Signal
from django.utils import timezone

FEATURES = (
    "schedule",
    "calendar",
    "rsvp",
    "attendance",
    "report",
    "wrapup",
    "tables",
    "table_updates",
    "recap",
    "settings",
    "rumours",
    "lineup",
    "initiative",
    "story",
)

# --- Timezone helpers --------------------------------------------------------


def club_zone(club):
    """Return a ZoneInfo for the club's timezone, falling back to settings.TIME_ZONE."""
    try:
        return ZoneInfo(club.timezone)
    except ZoneInfoNotFoundError:
        return ZoneInfo(getattr(settings, "TIME_ZONE", "UTC"))


def to_club_local(club, dt):
    """Convert an aware UTC datetime to the club's local time."""
    if dt.tzinfo is None:
        raise ValueError("to_club_local requires an aware datetime")
    return dt.astimezone(club_zone(club))


def club_day(club, moment):
    """Convert an aware datetime to a club date. Keep dates and None as given."""
    if isinstance(moment, datetime):
        return to_club_local(club, moment).date()
    return moment


def club_today(club):
    """Return the current date in the club's time zone."""
    return club_day(club, timezone.now())


def from_club_local(club, naive):
    """Convert a naive datetime (in club local time) to aware UTC.

    Rejects aware input. DST gap times resolve with fold=0 (PEP 495).
    """
    if naive.tzinfo is not None:
        raise ValueError("from_club_local requires a naive datetime")
    zone = club_zone(club)
    aware = naive.replace(tzinfo=zone, fold=0)
    return aware.astimezone(UTC)


# --- Permissions -------------------------------------------------------------


def can_manage_sessions(user, club):
    """Return True if the user can create/edit/cancel sessions and take attendance.

    True for club admins, game masters, and superusers.
    """
    if user.is_superuser:
        return True
    from accounts.permissions import membership_in

    membership = membership_in(user, club.pk)
    if not membership:
        return False
    return membership.is_club_admin or membership.is_game_master


def character_is_active(character):
    """Return True if the character can RSVP or be marked for attendance.

    A character is active when it is neither archived nor dead. A past session
    keeps characters that already have an attendance row for it; that rule is
    applied by the caller (active_characters in services_attendance), not here.
    """
    if character.is_archived or character.is_dead:
        return False
    return character.owner is None or character.owner.deactivated_at is None


# --- Signal ------------------------------------------------------------------


attendance_saved = Signal()
"""Sent after attendance is saved.

Provides: session (PlaySession), characters (list[Character]), by (User).
"""


# --- Section registry --------------------------------------------------------


_sections = {}


def register_session_section(key, order, template, context_fn, visible_fn=None):
    """Register a section for the session detail page.

    Args:
        key: Unique identifier for the section. Re-registering replaces the entry.
        order: Integer sort order (lower first).
        template: Template path to render for this section.
        context_fn: Callable(request, session) -> dict of extra context.
        visible_fn: Optional callable(request, session) -> bool. Defaults to always visible.
    """
    _sections[key] = {
        "key": key,
        "order": order,
        "template": template,
        "context_fn": context_fn,
        "visible_fn": visible_fn or (lambda request, session: True),
    }


def session_sections(request, session):
    """Return visible sections for a session, sorted by (order, key)."""
    visible = [s for s in _sections.values() if s["visible_fn"](request, session)]
    visible.sort(key=lambda s: (s["order"], s["key"]))
    return visible


# --- Auto-discovery ----------------------------------------------------------


def discover_module(feature, prefix, package="play_sessions"):
    """Import urls_<feature> or hooks_<feature> from the package.

    Returns the module object if found, None if the module does not exist.
    Raises ImportError if the module exists but fails to import.
    """
    module_name = f"{package}.{prefix}_{feature}"
    if importlib.util.find_spec(module_name) is None:
        return None
    # import_module caches in sys.modules, so each module runs once.
    return importlib.import_module(module_name)


def collect_urlpatterns(attr, *, features=FEATURES, package="play_sessions"):
    """Collect urlpatterns from the urls_<feature> modules of `features` in `package`."""
    patterns = []
    for feature in features:
        module = discover_module(feature, "urls", package)
        if module and hasattr(module, attr):
            patterns.extend(getattr(module, attr))
    return patterns


def load_hooks(*, features=FEATURES, package="play_sessions"):
    """Call register() on the hooks_<feature> modules of `features` in `package`."""
    for feature in features:
        module = discover_module(feature, "hooks", package)
        if module and hasattr(module, "register"):
            module.register()
