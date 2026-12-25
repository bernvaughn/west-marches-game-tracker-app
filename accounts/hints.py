"""Per-member dismissal of dashboard hints.

A row stores that a member hid one hint (``key``), for themselves or for one
character. The caller decides expiry by comparing the stored date.
"""

import re

from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from .models import HintDismissal

KEY_RE = re.compile(r"^[a-z0-9_]+(:[a-z0-9_]+)*$")
MAX_KEY_LENGTH = 64


def valid_key(key):
    """Return True when ``key`` is a well-formed hint key, e.g. ``todo:rumours``."""
    return bool(key) and len(key) <= MAX_KEY_LENGTH and bool(KEY_RE.match(key))


def _character_id(character):
    return getattr(character, "pk", character)


def dismissed_at(membership, key, character=None):
    """Return when the member hid the hint (for the character, if given), or None."""
    if membership is None:
        return None
    return (
        HintDismissal.objects.filter(
            membership=membership, key=key, character_id=_character_id(character)
        )
        .values_list("dismissed_at", flat=True)
        .first()
    )


def dismiss(membership, key, character=None):
    """Hide the hint for the member (or one character) and return the row.

    A second call refreshes the date. Raises ValueError on a bad key.
    """
    if not valid_key(key):
        raise ValueError(f"Bad hint key: {key!r}")
    lookup = {
        "membership": membership,
        "key": key,
        "character_id": _character_id(character),
    }
    defaults = {"dismissed_at": timezone.now(), "club": membership.club}
    try:
        with transaction.atomic():
            row, _ = HintDismissal.objects.update_or_create(defaults=defaults, **lookup)
    except IntegrityError:
        row = HintDismissal.objects.get(**lookup)
        row.dismissed_at = defaults["dismissed_at"]
        row.save(update_fields=["dismissed_at"])
    return row


def clear(membership, key, character=None):
    """Show the hint again. No row is not an error."""
    HintDismissal.objects.filter(
        membership=membership, key=key, character_id=_character_id(character)
    ).delete()


def dismissed_keys(membership, keys, characters=()):
    """Return ``{(key, character_id or None): dismissed_at}`` using one query.

    Member-level rows for ``keys`` are always included, plus the rows of the
    given ``characters`` (objects or ids). Empty ``keys`` makes no query.
    """
    keys = list(keys)
    if membership is None or not keys:
        return {}
    ids = [_character_id(c) for c in characters]
    rows = HintDismissal.objects.filter(membership=membership, key__in=keys).filter(
        Q(character__isnull=True) | Q(character_id__in=ids)
    )
    return {(r.key, r.character_id): r.dismissed_at for r in rows}
