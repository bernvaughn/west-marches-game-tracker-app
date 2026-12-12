"""Gate that decides which street building kinds a club shows.

Each street building kind maps to a feature toggle. A kind is shown only when
its feature is on for the club. The cartographer and graveyard buildings do not
exist yet (Town stories U247/U248); this module only provides the gate and its
tests so the Town task can call it when it renders them.

Kind to feature map (stated in Round 45 story U231):
    shop and stall -> ``shops``
    cartographer   -> ``map``
    graveyard      -> ``graveyard``

Filtering happens before ``street_lots`` so gaps and ``street_position`` order
of the kept kinds never change. A kind that is off is hidden, never deleted.
"""

from accounts.features import feature_enabled

# Ordered mapping of street building kind -> feature key.
STREET_KIND_FEATURE = {
    "shop": "shops",
    "stall": "shops",
    "cartographer": "map",
    "graveyard": "graveyard",
}


def street_kind_enabled(club, kind: str) -> bool:
    """Return True if street building ``kind`` is enabled for ``club``.

    Raises ``KeyError`` for an unknown kind (always-on areas have no toggle).
    """
    return feature_enabled(club, STREET_KIND_FEATURE[kind])


def enabled_street_kinds(club) -> list:
    """Return the ordered list of street building kinds that are on for ``club``."""
    return [kind for kind in STREET_KIND_FEATURE if street_kind_enabled(club, kind)]
