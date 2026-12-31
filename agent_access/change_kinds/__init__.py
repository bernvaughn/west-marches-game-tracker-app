"""Change kind registry.

Kinds are registered at import time. Tests can monkeypatch `_KINDS` to add fake kinds.
"""

from accounts.features import FEATURES_BY_KEY, feature_enabled

from .base import (
    ChangeInvalid,
    ChangeKind,
    ChangeNotApplicable,
    ChangeNotUndoable,
    ChangeStale,
    DiffRow,
)

_KINDS: dict[str, ChangeKind] = {}


def register(kind: ChangeKind) -> None:
    """Register a change kind. Raises if key already exists."""
    if kind.key in _KINDS:
        raise ChangeInvalid(f"Duplicate change kind: {kind.key}")
    _KINDS[kind.key] = kind


def get(key: str) -> ChangeKind:
    """Get a change kind by key. Raises ChangeInvalid if unknown."""
    try:
        return _KINDS[key]
    except KeyError as exc:
        raise ChangeInvalid(f"Unknown change kind: {key}") from exc


def all_kinds() -> list[ChangeKind]:
    """Return all registered kinds."""
    return list(_KINDS.values())


def game_master_keys():
    return {
        kind.key
        for kind in all_kinds()
        if getattr(kind, "game_master_kind", False) and kind.key != "bundle"
    }


def can_decide(user, club, change):
    """Admins decide every kind. GMs decide standalone GM proposals."""
    from accounts.permissions import is_club_admin, is_game_master

    if change.club_id != club.pk:
        return False
    return is_club_admin(user, club) or (
        is_game_master(user, club)
        and change.parent_id is None
        and change.kind in game_master_keys()
    )


def feature_off_message(club, feature_key: str) -> str | None:
    """Return a plain sentence naming the off feature, or None if it is on.

    Re-reads the club from the database so a toggle takes effect on the next
    call even when the passed club instance is stale.
    """
    from accounts.models import Club

    club = Club.objects.get(pk=club.pk)
    if not feature_enabled(club, feature_key):
        feature = FEATURES_BY_KEY[feature_key]
        return (
            f"{feature.label} is turned off for this club. "
            "Ask a club admin to turn it on in Settings > Features."
        )
    return None


def refuse_if_off(club, kind: ChangeKind) -> None:
    """Raise ChangeInvalid with the off-feature sentence when the kind's feature is off.

    Does nothing when the kind has no feature or the feature is on.
    """
    feature = getattr(kind, "feature", None)
    if feature is not None:
        message = feature_off_message(club, feature)
        if message is not None:
            raise ChangeInvalid(message)


def admin_only_message(connection, kind: ChangeKind) -> str | None:
    """Explain why the connection cannot propose a restricted change."""
    from accounts.permissions import is_club_admin, is_game_master

    if getattr(kind, "club_admin_only", False):
        if not is_club_admin(connection.user, connection.club):
            return (
                "Only a club admin's connection can propose this change. "
                "Ask a club admin to connect their agent."
            )
    elif getattr(kind, "game_master_kind", False):
        if not (
            is_game_master(connection.user, connection.club)
            or is_club_admin(connection.user, connection.club)
        ):
            return "Only a GM's or club admin's connection can propose this change."
    return None


def kind_feature_off(change) -> str | None:
    """Return the off-feature sentence for a change's kind, or None if it can proceed."""
    try:
        kind = get(change.kind)
    except ChangeInvalid:
        return None
    feature = getattr(kind, "feature", None)
    if feature is None:
        return None
    return feature_off_message(change.club, feature)


def off_feature_label(change) -> str | None:
    """Return the feature label for a change's kind when the feature is off, else None.

    Used for display: "Waiting: <Feature> is off."
    """
    try:
        kind = get(change.kind)
    except ChangeInvalid:
        return None
    feature = getattr(kind, "feature", None)
    if feature is None:
        return None
    if feature_off_message(change.club, feature) is None:
        return None
    return FEATURES_BY_KEY[feature].label


# Import shop_create to register it
# Import downtime action kinds to register them
# Import item kinds to register them
# Import quest kinds to register them
# Import starting equipment kinds to register them
from . import (  # noqa: E402
    bundle,  # noqa: F401
    character_option,  # noqa: F401
    downtime_action_create,  # noqa: F401
    downtime_action_retire,  # noqa: F401
    downtime_action_update,  # noqa: F401
    enchanted_item_create,  # noqa: F401
    enchantment_create,  # noqa: F401
    enchantment_retire,  # noqa: F401
    enchantment_update,  # noqa: F401
    feat,  # noqa: F401
    feature_request,  # noqa: F401
    goal_create,  # noqa: F401
    goal_update,  # noqa: F401
    item_create,  # noqa: F401
    item_retire,  # noqa: F401
    item_update,  # noqa: F401
    map_location,  # noqa: F401
    map_terrain,  # noqa: F401
    option_feature,  # noqa: F401
    parcel,  # noqa: F401
    quest_create,  # noqa: F401
    quest_retire,  # noqa: F401
    quest_update,  # noqa: F401
    rotation_create,  # noqa: F401
    rotation_retire,  # noqa: F401
    rotation_update,  # noqa: F401
    shop_create,  # noqa: F401
    shop_stock_update,  # noqa: F401
    spell,  # noqa: F401
    starting_background_entry,  # noqa: F401
    starting_background_entry_remove,  # noqa: F401
    starting_class_entry,  # noqa: F401
    starting_class_entry_remove,  # noqa: F401
    starting_level_grant,  # noqa: F401
    starting_level_remove,  # noqa: F401
    starting_magic_entitlement,  # noqa: F401
    starting_magic_remove,  # noqa: F401
    subclass,  # noqa: F401
    tag,  # noqa: F401
    tile_visits,  # noqa: F401
)

# Re-export for convenience
__all__ = [
    "ChangeInvalid",
    "ChangeKind",
    "ChangeNotApplicable",
    "ChangeStale",
    "ChangeNotUndoable",
    "DiffRow",
    "register",
    "get",
    "all_kinds",
    "can_decide",
    "game_master_keys",
    "feature_off_message",
    "refuse_if_off",
    "admin_only_message",
    "kind_feature_off",
    "off_feature_label",
]
