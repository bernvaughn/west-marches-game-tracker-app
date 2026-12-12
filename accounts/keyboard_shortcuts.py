"""One registry of keyboard shortcuts.

Both ``shortcuts.js`` and the help popup read from here, so the help can never
differ from what the keys do.  URLs come from the nav registry (never hard
coded); role visibility is decided by the same ``check`` callables the menu
uses.
"""

from typing import NamedTuple

from .features import feature_enabled, feature_for_url_name


class KeyboardShortcut(NamedTuple):
    id: str
    keys: tuple[str, ...]  # e.g. ("h",) or ("i", "c")
    label: str  # human-readable label, e.g. "Home"
    action: str  # key into HANDLERS in shortcuts.js
    url_name: str | None = None  # nav URL name to resolve (None = no URL)
    aliases: tuple[str, ...] = ()  # all working modifier aliases (Ctrl/Cmd+x)
    visible_aliases: tuple[str, ...] = ()  # aliases shown in the help popup
    needs_list: bool = False  # j/k: only show if page has list items
    needs_user: bool = False  # palette: only show when signed in


SHORTCUTS = (
    KeyboardShortcut(
        id="home",
        keys=("h",),
        label="Home",
        action="nav",
        url_name="club_home",
    ),
    KeyboardShortcut(
        id="character",
        keys=("i", "c"),
        label="Character",
        action="nav",
        url_name="characters:mine",
    ),
    KeyboardShortcut(
        id="map",
        keys=("m",),
        label="Map",
        action="nav",
        url_name="map:index",
    ),
    KeyboardShortcut(
        id="quests",
        keys=("q",),
        label="Quests",
        action="nav",
        url_name="quests:index",
    ),
    KeyboardShortcut(
        id="shops",
        keys=("s",),
        label="Shops",
        action="nav",
        url_name="shops:index",
    ),
    KeyboardShortcut(
        id="downtime",
        keys=("t",),
        label="Downtime",
        action="nav",
        url_name="downtime:play",
    ),
    KeyboardShortcut(
        id="next_item",
        keys=("j",),
        label="Next item in list",
        action="nextItem",
        needs_list=True,
    ),
    KeyboardShortcut(
        id="prev_item",
        keys=("k",),
        label="Previous item in list",
        action="prevItem",
        needs_list=True,
    ),
    KeyboardShortcut(
        id="command_palette",
        keys=("/",),
        label="Command palette",
        action="commandPalette",
        needs_user=True,
        aliases=("g", "k"),  # Ctrl/Cmd+G hidden (test alias); Ctrl/Cmd+K visible
        visible_aliases=("k",),  # only Ctrl/Cmd+K shown in popup
    ),
    KeyboardShortcut(
        id="help",
        keys=("?",),
        label="Keyboard shortcuts",
        action="help",
    ),
)


def shortcuts_for(request):
    """Return the list of shortcuts that work on the current page for this
    request's user.  Each entry is a dict with id, keys, display, label,
    action, url, needs_list.

    ``url`` is resolved through :func:`navigation.link_url` so it always
    matches what the menu shows.  Off club pages, nav shortcuts get no URL
    and are omitted.
    """
    from . import navigation

    user = getattr(request, "user", None)
    club = getattr(request, "club", None)
    has_club = club is not None

    result = []
    for sc in SHORTCUTS:
        # needs_user: only show when someone is signed in.
        if sc.needs_user and (user is None or not user.is_authenticated):
            continue

        entry = {
            "id": sc.id,
            "keys": list(sc.keys),
            "label": sc.label,
            "action": sc.action,
            "url": None,
            "needs_list": sc.needs_list,
            "aliases": list(sc.aliases),
            "visible_aliases": list(sc.visible_aliases),
        }

        if sc.url_name is not None:
            if not has_club:
                continue
            # Skip shortcuts whose feature is off for this club, even if no nav
            # entry covers the url_name (belt and suspenders: link_url already
            # returns None for hidden entries, but this guards against shortcuts
            # with no matching nav entry).
            key = feature_for_url_name(sc.url_name)
            if key is not None and not feature_enabled(club, key):
                continue
            url = navigation.link_url(request, sc.url_name)
            if url is None:
                continue
            entry["url"] = url

        result.append(entry)
    return result
