"""Core contract for the newsletter app.

Copied from play_sessions/core.py: a FEATURES tuple, auto-discovery of
urls_<feature> and hooks_<feature> modules, collect_urlpatterns and load_hooks.
"""

import importlib
import importlib.util
from datetime import UTC

from django.conf import settings

try:
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
except ImportError:  # pragma: no cover - Python < 3.9
    from backports.zoneinfo import ZoneInfo, ZoneInfoNotFoundError

FEATURES = ("post", "pre", "issue", "archive", "publish", "dashboard", "reminder")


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


def from_club_local(club, naive):
    """Convert a naive datetime (in club local time) to aware UTC.

    Rejects aware input. DST gap times resolve with fold=0 (PEP 495).
    """
    if naive.tzinfo is not None:
        raise ValueError("from_club_local requires a naive datetime")
    zone = club_zone(club)
    aware = naive.replace(tzinfo=zone, fold=0)
    return aware.astimezone(UTC)


def discover_module(feature, prefix, package="newsletter"):
    """Import urls_<feature> or hooks_<feature> from the package.

    Returns the module object if found, None if the module does not exist.
    Raises ImportError if the module exists but fails to import.
    """
    module_name = f"{package}.{prefix}_{feature}"
    if importlib.util.find_spec(module_name) is None:
        return None
    # import_module caches in sys.modules, so each module runs once.
    return importlib.import_module(module_name)


def collect_urlpatterns(attr):
    """Collect urlpatterns from all urls_<feature> modules."""
    patterns = []
    for feature in FEATURES:
        module = discover_module(feature, "urls")
        if module and hasattr(module, attr):
            patterns.extend(getattr(module, attr))
    return patterns


def load_hooks():
    """Call register() on all hooks_<feature> modules."""
    for feature in FEATURES:
        module = discover_module(feature, "hooks")
        if module and hasattr(module, "register"):
            module.register()
