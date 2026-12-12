"""Registry of top-bar navigation entries (U29).

Each app registers entries from `apps.py` `ready()`. `check(request) -> bool`;
`None` means always shown. All club pages take the club slug unless
`club_required=False` is passed.
"""

from typing import NamedTuple

from django.urls import reverse

from .apps import is_admin, is_gm, is_gm_or_admin
from .features import feature_enabled, feature_for_url_name

GROUPS = (
    "primary",
    "home",
    "character",
    "items",
    "quests",
    "map",
    "sessions",
    "downtime",
    "club",
    "mail",
    "agent",
    "account",
    "siteadmin",
)

# Menu groups in display order: (key, heading, icon). Read by the top bar and club home (U60).
MENU_GROUPS = (
    ("home", "Home", "house-door"),
    ("character", "Characters", "person"),
    ("items", "Items and shops", "bag"),
    ("quests", "Quests", "journal-text"),
    ("map", "Map", "map"),
    ("sessions", "Sessions", "calendar-event"),
    ("downtime", "Downtime and money", "hourglass-split"),
    ("club", "Club", "people"),
    ("mail", "Mail", "envelope"),
    ("agent", "Agent access", "robot"),
    ("account", "Account", "gear"),
    ("siteadmin", "Site admin", "gear-fill"),
)


class NavEntry(NamedTuple):
    group: str
    # label is either a static string or a callable(request) -> str so the
    # label can be computed per request (e.g. a dynamic count).
    label: object
    url_name: str
    check: object
    order: int
    icon: object = None
    shortcut_order: object = None
    shortcut_label: object = None
    also_current: tuple = ()
    club_required: bool = True
    audience: str = "player"


class NavLink(NamedTuple):
    label: str
    url: str
    url_name: str
    active: bool
    icon: object = None
    audience: str = "player"


_entries = []


def _derive_audience(group: str, check: object) -> str:
    """Audience for a nav entry: "player", "gm" or "admin" (default "player").

    is_admin means club-admin only -> "admin". is_gm or is_gm_or_admin -> "gm"
    (owner's rule: a link open to both GMs and club admins shows as GM use).
    Otherwise "player". The legacy group fallbacks have been removed.
    """
    if check is is_admin:
        return "admin"
    if check is is_gm or check is is_gm_or_admin:
        return "gm"
    if group == "siteadmin":
        return "admin"
    return "player"


def register(
    group,
    label,
    url_name,
    check=None,
    order=100,
    icon=None,
    shortcut_order=None,
    shortcut_label=None,
    also_current=(),
    club_required=True,
):
    if group not in GROUPS:
        raise ValueError(f"Unknown navigation group: {group!r}")
    for existing in _entries:
        if existing.group == group and existing.url_name == url_name:
            return existing
    entry = NavEntry(
        group,
        label,
        url_name,
        check,
        order,
        icon,
        shortcut_order,
        shortcut_label,
        also_current,
        club_required,
        _derive_audience(group, check),
    )
    _entries.append(entry)
    return entry


def _visible_entries(request):
    """Return a list of (entry, label, url) for nav entries visible to this request.

    Factored out of :func:`entries_for` so :func:`link_url` can reuse the same
    visibility logic.  The menu and the shortcut registry both use this, so a
    link is resolvable iff the menu shows it.  Results are cached on the
    request to avoid re-running the visibility loop when both the menu and
    the shortcut registry need the same data.  The `active` flag is NOT cached
    because it depends on ``resolver_match`` which can change per request.
    The cache key includes the user pk to handle test cases that reuse request
    objects with different users.
    """
    user = getattr(request, "user", None)
    cache_key = f"_wm_visible_entries_{getattr(user, 'pk', 'anonymous')}"
    cached = getattr(request, cache_key, None)
    if cached is not None:
        return cached

    if user is None or not user.is_authenticated:
        setattr(request, cache_key, [])
        return []
    # For account links, we don't need a club
    club = getattr(request, "club", None)
    has_club = club is not None
    result = []
    for entry in sorted(
        _entries, key=lambda e: (e.order, e.label if isinstance(e.label, str) else "")
    ):
        if entry.check is not None and not entry.check(request):
            continue
        # Skip club-required entries when there's no club
        if entry.club_required and not has_club:
            continue
        # Hide entries whose feature is off for this club. Account entries
        # (club_required=False) have no club, so they stay.
        if has_club:
            key = feature_for_url_name(entry.url_name)
            if key is not None and not feature_enabled(club, key):
                continue
        # A label may be a callable(request) -> str (dynamic label).
        label = entry.label(request) if callable(entry.label) else entry.label
        if entry.club_required:
            url = reverse(entry.url_name, args=[club.slug])
        else:
            url = reverse(entry.url_name)
        result.append((entry, label, url))
    setattr(request, cache_key, result)
    return result


def link_url(request, url_name):
    """Return the URL for ``url_name`` if a visible nav entry covers it.

    A nav entry covers ``url_name`` when its own ``url_name`` matches or when
    ``url_name`` is listed in its ``also_current``.  Returns None when no
    visible entry covers it (e.g. off a club page, or the user cannot see that
    page).  This is "the same place the menu does" for URLs.
    """
    for entry, _label, url in _visible_entries(request):
        if entry.url_name == url_name or url_name in entry.also_current:
            return url
    return None


def entries_for(request):
    match = getattr(request, "resolver_match", None)
    current = match.view_name if match else None
    result = {group: [] for group in GROUPS}
    shortcuts = []
    for entry, label, url in _visible_entries(request):
        active = current is not None and current in (entry.url_name, *entry.also_current)
        link = NavLink(
            label,
            url,
            entry.url_name,
            active,
            entry.icon,
            entry.audience,
        )
        result[entry.group].append(link)
        if entry.icon and entry.shortcut_order is not None and entry.audience == "player":
            key = entry.shortcut_order
            shortcuts.append((key, link._replace(label=entry.shortcut_label or link.label)))
    result["primary"].extend(link for _, link in sorted(shortcuts, key=lambda t: t[0]))
    return result
