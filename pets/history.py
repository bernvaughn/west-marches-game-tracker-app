"""Append-only history recording for pets."""

from pets.models import PetHistory


def record_history(pet, kind, actor, old=None, new=None):
    """Create and return a :class:`PetHistory` row.

    Validates ``kind`` against the history choices and raises
    :class:`ValueError` for an unknown kind. Anonymous or ``None`` actor is
    allowed (system-triggered changes).
    """
    if kind not in dict(PetHistory.Kind.choices):
        raise ValueError(f"Unknown pet history kind: {kind!r}")
    return PetHistory.objects.create(
        pet=pet,
        kind=kind,
        actor=actor,
        old_value=old,
        new_value=new,
    )
