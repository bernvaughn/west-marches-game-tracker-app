"""Plain helpers that make club feats with effects. Not pytest fixtures."""

from character_options.effects import normalize
from character_options.models import Feat


def _feat(club, name, effects, **kw):
    kw.setdefault("category", "general")
    return Feat.objects.create(club=club, name=name, effects=normalize(effects), **kw)


def tough(club, **kw):
    """Tough: max HP +2 per level."""
    return _feat(
        club,
        "Tough",
        [{"target": "max_hp", "amount": "per_level", "value": 2}],
        **kw,
    )


def observant(club, **kw):
    """Observant: passive Perception +5."""
    return _feat(
        club,
        "Observant",
        [{"target": "passive_perception", "amount": "fixed", "value": 5}],
        **kw,
    )


def alert_2014(club, **kw):
    """Alert (2014): initiative +5."""
    return _feat(
        club,
        "Alert 2014",
        [{"target": "initiative", "amount": "fixed", "value": 5}],
        **kw,
    )


def asi_feat(club, **kw):
    """Ability Score Improvement: +2 to one ability or +1 to two, up to 20."""
    return _feat(
        club,
        "Ability Score Improvement",
        [
            {
                "target": "ability",
                "key": "choice",
                "choose": {"count": 2, "from": [], "same_max": 2},
                "amount": "fixed",
                "value": 1,
                "cap": 20,
            }
        ],
        **kw,
    )
