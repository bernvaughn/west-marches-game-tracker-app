"""Feature registry for per-club feature toggles.

This module defines the eleven togglable features, their metadata, and URL mappings.
It also provides helper functions and a signal for feature toggle changes.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from django.dispatch import Signal
from django.urls import ResolverMatch

if TYPE_CHECKING:
    from .models import Club


@dataclass(frozen=True)
class Feature:
    """A togglable feature in the app.

    Attributes:
        key: Machine-readable key (e.g., "shops").
        label: Human-readable label (e.g., "Shops").
        hides: Plain one-line description of what the feature hides.
        namespaces: Tuple of URL namespaces this feature owns (e.g., ("shops",)).
        url_names: Tuple of exact "ns:name" URL names this feature owns
            (e.g., ("accounts:stock_request_new",)).
        depends_on: Human-readable note about dependencies on other features.
        requires: Tuple of feature keys that must also be on for URLs of this
            feature to be reachable (e.g., newsletter requires sessions).
    """

    key: str
    label: str
    hides: str
    namespaces: tuple[str, ...]
    url_names: tuple[str, ...]
    depends_on: str
    requires: tuple[str, ...] = ()


# Ordered tuple of all eleven features. Order is the display order in settings.
FEATURES: tuple[Feature, ...] = (
    Feature(
        key="shops",
        label="Shops",
        hides="All shop pages, player stalls, stock requests, and buy/sell actions",
        namespaces=("shops",),
        url_names=("accounts:stock_request_new", "items:where_to_buy"),
        depends_on="Stalls and stock requests follow this toggle",
    ),
    Feature(
        key="quests",
        label="Quests",
        hides="Quest list, detail, turn-in, and quest management",
        namespaces=("quests",),
        url_names=(),
        depends_on="Quest-needed warnings vanish when off",
    ),
    Feature(
        key="downtime",
        label="Downtime",
        hides="Downtime actions, points, agenda, and requests",
        namespaces=("downtime",),
        url_names=(),
        depends_on="Attendance records kept; points held until a club admin pays or clears them",
    ),
    Feature(
        key="map",
        label="Map",
        hides="Hex map, locations, visits, credit, requests, and XP table",
        namespaces=("map",),
        url_names=(),
        depends_on="Level and XP still show on character sheet",
    ),
    Feature(
        key="sessions",
        label="Sessions",
        hides="Session calendar, RSVP, attendance, recap, wrap-up, and public feed",
        namespaces=("play_sessions", "play_sessions_public"),
        url_names=("mail_public:email_rsvp", "mail:reminder_settings"),
        depends_on="RSVP and calendar feed follow this toggle; reminders follow sessions",
    ),
    Feature(
        key="stats",
        label="Stats",
        hides="Character stats page and stat cards on dashboard/sheet",
        namespaces=(),
        url_names=("characters:stats",),
        depends_on="Header level/stat numbers still show",
    ),
    Feature(
        key="newsletter",
        label="Newsletter",
        hides="Issue pages, archive, dashboard reminder, and newsletter email",
        namespaces=("newsletter",),
        url_names=(),
        depends_on="Requires Sessions on; draft and published issues are kept when off",
        requires=("sessions",),
    ),
    Feature(
        key="pets",
        label="Pets",
        hides="Your pets page, the club pets page, pet awards, selling pets, and the sheet panel",
        namespaces=("pets",),
        url_names=(),
        depends_on="Pets, histories and sale percentage are kept when off",
    ),
    Feature(
        key="graveyard",
        label="The Fallen",
        hides="Fallen characters page",
        namespaces=(),
        url_names=("characters:fallen",),
        depends_on="Dead characters remain in ledger and history",
    ),
    Feature(
        key="multiclassing",
        label="Multiclassing",
        hides="Adding a new class on level up and on the Classes page",
        namespaces=(),
        url_names=(),
        depends_on="Characters with more than one class keep them",
    ),
    Feature(
        key="goals",
        label="Club goals",
        hides="Club goals pages, giving to goals, and goal buildings in town",
        namespaces=("goals",),
        url_names=(),
        depends_on="Gifts stay spent; goals and buildings return when on",
    ),
)

# Convenience lookups
FEATURE_KEYS: tuple[str, ...] = tuple(f.key for f in FEATURES)
FEATURES_BY_KEY: dict[str, Feature] = {f.key: f for f in FEATURES}


TOWN_URL_NAME = "shops:index"
# URL namespaces gated only by the owner plan (no club switch): namespace -> plan key.
PLAN_GATED_NAMESPACES = {"agent_access": "agent_access"}
TOWN_FEATURES = ("shops", "quests", "downtime", "map", "graveyard", "goals")


def feature_for_url_name(url_name: str) -> str | None:
    """Return the feature key for a URL name, or None if not a toggled feature.

    Matches exact ``ns:name`` against ``url_names`` first, then falls back to
    matching the namespace against ``namespaces``. Returns ``None`` for
    unnamespaced names (e.g. ``club_home``, ``home``) which are always-on areas.

    Args:
        url_name: A URL name like ``"shops:index"`` or ``"club_home"``.

    Returns:
        The feature key if the URL name maps to a toggled feature, else None.
    """
    if ":" in url_name:
        ns, name = url_name.split(":", 1)
    else:
        ns, _name = "", url_name

    # Check exact url_name (ns:name)
    for feature in FEATURES:
        if url_name in feature.url_names:
            return feature.key

    # Check namespace
    if ns:
        for feature in FEATURES:
            if ns in feature.namespaces:
                return feature.key

    return None


def feature_for_match(resolver_match: ResolverMatch | None) -> str | None:
    """Return the feature key for a resolver match, or None if not a toggled feature.

    Checks exact ``ns:name`` first, then falls back to namespace.
    """
    if resolver_match is None:
        return None

    url_name = resolver_match.url_name
    if not url_name:
        return None

    ns = resolver_match.namespace
    full_name = f"{ns}:{url_name}" if ns else url_name
    return feature_for_url_name(full_name)


def _disabled_keys(club) -> frozenset[str]:
    """Return the set of disabled feature keys for a club."""
    if club is None:
        return frozenset()
    disabled = getattr(club, "disabled_features", None)
    if not isinstance(disabled, list):
        return frozenset()
    # Filter out unknown keys (future-proofing)
    return frozenset(k for k in disabled if k in FEATURES_BY_KEY)


def _plan_locked_keys(club) -> frozenset[str]:
    """Feature keys the club's owner plan does not allow (memoized per owner)."""
    if club is None or getattr(club, "owner_id", None) is None:
        return frozenset()
    cached = club.__dict__.get("_plan_locked")
    if cached is not None and cached[0] == club.owner_id:
        return cached[1]
    from . import plan_limits

    keys = frozenset(k for k in FEATURE_KEYS if not plan_limits.plan_allows(club, k))
    club.__dict__["_plan_locked"] = (club.owner_id, keys)
    return keys


def feature_locked_by_plan(club, key: str) -> bool:
    """Return True when the club's plan does not allow the feature."""
    if key not in FEATURES_BY_KEY:
        raise KeyError(f"Unknown feature key: {key}")
    return key in _plan_locked_keys(club)


def feature_switch_on(club, key: str) -> bool:
    """Return the stored club switch only, ignoring the plan."""
    if key not in FEATURES_BY_KEY:
        raise KeyError(f"Unknown feature key: {key}")
    return key not in _disabled_keys(club)


def feature_off_context(club, key: str) -> dict:
    """Context for feature_off.html, with the needs-Plus variant when the plan is why."""
    from . import plan_limits

    feature = FEATURES_BY_KEY[key]
    locked = feature_locked_by_plan(club, key)
    return {
        "feature": feature,
        "club": club,
        "plan_locked": locked,
        "plan_message": plan_limits.needs_plus_message(feature.label) if locked else "",
    }


def feature_enabled(club, key: str) -> bool:
    """Return True if a feature is enabled for a club.

    The club switch must be on and the owner's plan must allow the feature.

    Args:
        club: Club instance, or None (treated as all on).
        key: Feature key (must be in FEATURES_BY_KEY).

    Returns:
        True if enabled, False if disabled.

    Raises:
        KeyError: If key is not a known feature (always-on areas are a programmer error).
    """
    if key not in FEATURES_BY_KEY:
        raise KeyError(f"Unknown feature key: {key}. Always-on areas have no toggle.")
    if club is None:
        return True
    return key not in _disabled_keys(club) and key not in _plan_locked_keys(club)


def town_enabled(club) -> bool:
    """Town is available while any of its building kinds is enabled."""
    return any(feature_enabled(club, key) for key in TOWN_FEATURES)


def url_enabled(club, url_name: str) -> bool:
    if url_name == TOWN_URL_NAME:
        return town_enabled(club)
    plan_key = PLAN_GATED_NAMESPACES.get(url_name.partition(":")[0]) if ":" in url_name else None
    if plan_key is not None and club is not None:
        from . import plan_limits

        if not plan_limits.plan_allows(club, plan_key):
            return False
    key = feature_for_url_name(url_name)
    return key is None or feature_enabled(club, key)


def enabled_features(club) -> list[str]:
    """Return the ordered list of enabled feature keys for a club.

    Args:
        club: Club instance, or None (returns all eleven keys).

    Returns:
        List of feature keys in display order.
    """
    if club is None:
        return list(FEATURE_KEYS)
    off = _disabled_keys(club) | _plan_locked_keys(club)
    return [f.key for f in FEATURES if f.key not in off]


def set_feature(club, key: str, on: bool) -> bool:
    """Enable or disable a feature for a club.

    Args:
        club: Club instance.
        key: Feature key.
        on: True to enable, False to disable.

    Returns:
        True if the value changed, False if it was already set.

    Raises:
        KeyError: If key is not a known feature.
    """
    if key not in FEATURES_BY_KEY:
        raise KeyError(f"Unknown feature key: {key}")

    if club is None:
        return False

    disabled = list(getattr(club, "disabled_features", None) or [])
    currently_disabled = key in disabled

    if on and currently_disabled:
        disabled.remove(key)
        club.disabled_features = disabled
        club.save(update_fields=["disabled_features"])
        feature_toggled.send(sender=None, club=club, key=key, enabled=True)
        return True
    elif not on and not currently_disabled:
        disabled.append(key)
        club.disabled_features = disabled
        club.save(update_fields=["disabled_features"])
        feature_toggled.send(sender=None, club=club, key=key, enabled=False)
        return True

    return False


# Signal sent when a feature is toggled for a club.
# Provides: club, key, enabled
feature_toggled = Signal()


def clubs_with_feature(key: str) -> list["Club"]:
    """Return the active clubs with the feature enabled, ordered by name.

    Archived clubs and clubs whose plan locks the feature are skipped.

    Used by scheduled jobs and management commands to skip clubs where
    a feature is off, in one filter line.

    Args:
        key: Feature key (must be in FEATURES_BY_KEY).

    Returns:
        List of Club instances with the key enabled.

    Raises:
        KeyError: If key is not a known feature.
    """
    if key not in FEATURES_BY_KEY:
        raise KeyError(f"Unknown feature key: {key}")
    from .models import Club

    clubs = Club.objects.filter(archived_at__isnull=True).select_related("owner").order_by("name")
    return [club for club in clubs if feature_enabled(club, key)]


def feature_required(key: str):
    """Decorator for views that require a feature to be enabled.

    If the feature is off, returns the feature-off page (HTTP 404).
    Intended for views and for public-URL club resolvers.
    """
    from functools import wraps

    from django.shortcuts import render

    def decorator(view_func):
        @wraps(view_func)
        def _wrapped_view(request, *args, **kwargs):
            club = getattr(request, "club", None)
            if club is None:
                # Public URLs: resolve club from the request path
                # This is a fallback; the middleware handles most cases.
                from accounts.models import Club

                slug = kwargs.get("club_slug")
                if slug:
                    club = Club.objects.filter(slug=slug).first()

            if club is not None and not feature_enabled(club, key):
                # Feature is off for this club
                return render(
                    request,
                    "accounts/feature_off.html",
                    feature_off_context(club, key),
                    status=404,
                )
            return view_func(request, *args, **kwargs)

        return _wrapped_view

    return decorator


def _club_for_public_resolver(resolver_match: ResolverMatch, request) -> "Club | None":
    """Resolve the club for public URLs that have no club_slug.

    Handles:
    - play_sessions_public:feed -> SessionSettings.feed_token
    - mail_public:email_rsvp -> OneTimeToken peek "rsvp" -> PlaySession
    """
    if resolver_match is None:
        return None

    url_name = resolver_match.url_name
    namespace = resolver_match.namespace

    # play_sessions_public:feed -> token in path
    if namespace == "play_sessions_public" and url_name == "feed":
        token = resolver_match.kwargs.get("token")
        if token:
            from play_sessions.models import SessionSettings

            settings = SessionSettings.objects.filter(feed_token=token).first()
            if settings:
                return settings.club

    # mail_public:email_rsvp -> token in path -> OneTimeToken -> PlaySession
    if namespace == "mail_public" and url_name == "email_rsvp":
        token = resolver_match.kwargs.get("token")
        if token:
            from mail.tokens import peek
            from play_sessions.models import PlaySession

            token_obj = peek(token, "rsvp")
            if token_obj and token_obj.extra and "session_id" in token_obj.extra:
                session = PlaySession.objects.filter(pk=token_obj.extra["session_id"]).first()
                if session:
                    return session.club

    return None
