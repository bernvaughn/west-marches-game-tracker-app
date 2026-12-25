"""Feature gate for mail kinds.

Maps each email kind to the feature that controls it. Kinds not in the map
are never blocked (welcome, password_reset, email_change, test, unsubscribe),
except in demo mode, where every kind is blocked.
"""

from accounts.features import FEATURES_BY_KEY, feature_enabled
from sandbox.conf import demo_mode

DEMO_BLOCK = "demo"

# Map of mail kind -> feature key that controls it.
# Welcome, password_reset, email_change, test, unsubscribe are absent so never blocked.
KIND_FEATURES: dict[str, str] = {
    "reminder": "sessions",
    "cancel": "sessions",
    "change": "sessions",
    "rsvp": "sessions",
    "digest": "sessions",
    "newsletter": "newsletter",
    "newsletter_reminder": "newsletter",
}

# Map of preference kind -> feature key for the preferences page.
# Welcome and password_reset are always on. Notice (cancel/change) follows sessions.
PREF_KIND_FEATURES: dict[str, str] = {
    "reminder": "sessions",
    "notice": "sessions",
    "digest": "sessions",
    "newsletter": "newsletter",
    "newsletter_reminder": "newsletter",
}


def _check_required_features(club, feature_key: str) -> str | None:
    """Check if required features for a feature are enabled.

    Returns the first disabled required feature key, or None if all are enabled.
    """
    if club is None:
        return None

    feature = FEATURES_BY_KEY.get(feature_key)
    if not feature:
        return None

    for required_key in feature.requires:
        if not feature_enabled(club, required_key):
            return required_key

    return None


def blocked_feature(kind: str, club) -> str | None:
    """Return the off feature key for a mail kind, or None if not blocked.

    Args:
        kind: EmailMessage.Kind value.
        club: Club instance, or None (treated as all features on).

    Returns:
        "demo" in demo mode for every kind. Otherwise the feature key if the kind
        maps to a feature that is off, else None.
    """
    if demo_mode():
        return DEMO_BLOCK

    if club is None:
        return None

    feature_key = KIND_FEATURES.get(kind)
    if feature_key is None:
        # Kind not in map (welcome, password_reset, email_change, test, unsubscribe)
        return None

    # Check the feature itself first
    if not feature_enabled(club, feature_key):
        return feature_key

    # Then check required features
    required_off = _check_required_features(club, feature_key)
    if required_off:
        return required_off

    return None


def pref_blocked_feature(kind: str, club) -> str | None:
    """Return the off feature key for a preference kind, or None if not blocked.

    Used by the preferences page to decide whether to show a toggle.

    Args:
        kind: Preference kind ("reminder", "notice", "welcome", "password_reset").
        club: Club instance, or None (treated as all features on).

    Returns:
        The feature key if the kind maps to a feature that is off, else None.
    """
    if club is None:
        return None

    feature_key = PREF_KIND_FEATURES.get(kind)
    if feature_key is None:
        # Kind not in map (welcome, password_reset)
        return None

    # Check the feature itself first
    if not feature_enabled(club, feature_key):
        return feature_key

    # Then check required features
    required_off = _check_required_features(club, feature_key)
    if required_off:
        return required_off

    return None
