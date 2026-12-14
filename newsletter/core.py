"""Core contract for the newsletter app.

Holds the newsletter FEATURES tuple. The club time helpers and the urls_ and
hooks_ discovery come from play_sessions.core.
"""

from play_sessions import core as _session_core
from play_sessions.core import club_zone, from_club_local, to_club_local

__all__ = [
    "FEATURES",
    "club_zone",
    "collect_urlpatterns",
    "from_club_local",
    "load_hooks",
    "to_club_local",
]

FEATURES = ("post", "pre", "issue", "archive", "publish", "dashboard", "reminder")


def collect_urlpatterns(attr):
    """Collect urlpatterns from all newsletter urls_<feature> modules."""
    return _session_core.collect_urlpatterns(attr, features=FEATURES, package="newsletter")


def load_hooks():
    """Call register() on all newsletter hooks_<feature> modules."""
    _session_core.load_hooks(features=FEATURES, package="newsletter")
