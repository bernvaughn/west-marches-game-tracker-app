"""Recent links on the GM home (U573).

A small middleware keeps the last few distinct nav pages each person opened
in a club, in the Django session. The home resolves the stored ``url_name``s
at render time, so a link that is hidden now never shows.
"""

from . import navigation
from .htmx import is_htmx

MAX_RECENT = 6

_cache = {"size": -1, "names": frozenset()}


def session_key(slug):
    return f"wm_recent_links_{slug}"


def _club_nav_names():
    """url_names of club nav entries, built once and rebuilt if entries change."""
    size = len(navigation._entries)
    if _cache["size"] != size:
        _cache["names"] = frozenset(
            e.url_name for e in navigation._entries if e.club_required and e.url_name != "club_home"
        )
        _cache["size"] = size
    return _cache["names"]


def remember(request, url_name, slug):
    """Put ``url_name`` first in this club's list. Write the session only on change."""
    key = session_key(slug)
    current = list(request.session.get(key, []))
    updated = [url_name] + [n for n in current if n != url_name]
    updated = updated[:MAX_RECENT]
    if updated != current:
        request.session[key] = updated


class RecentLinksMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if request.method != "GET" or response.status_code != 200:
            return response
        match = getattr(request, "resolver_match", None)
        if match is None or match.view_name not in _club_nav_names():
            return response
        club = getattr(request, "club", None)
        user = getattr(request, "user", None)
        if club is None or user is None or not user.is_authenticated or is_htmx(request):
            return response
        remember(request, match.view_name, club.slug)
        return response


def recent_links(request):
    """NavLinks for this club's recent pages, newest first, visible ones only."""
    from .views.pins import pinnable

    club = getattr(request, "club", None)
    if club is None:
        return []
    names = request.session.get(session_key(club.slug), [])
    if not names:
        return []
    options = pinnable(request)
    return [options[n] for n in names if n in options]
