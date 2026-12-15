"""Delete one demo sandbox and every row that belongs to it."""

import logging

from django.db import transaction

from accounts.models import Club, Membership, User
from core.club_purge import (  # noqa: F401
    CHUNK,
    PurgeRefused,
    _chunks,
    _edges,
    _models,
    _plain,
    collect_rows,
    delete_rows,
)
from sandbox import conf
from sandbox.models import DemoSandbox

logger = logging.getLogger(__name__)


def purge_sandbox(sandbox):
    """Delete the sandbox club, its users and all dependent rows. Return the row count."""
    if not conf.demo_mode():
        raise PurgeRefused("Demo mode is off.")
    with transaction.atomic():
        current = DemoSandbox.objects.filter(pk=sandbox.pk).first()
        if current is None or current.club_id != sandbox.club_id:
            raise PurgeRefused("The club has no sandbox row.")
        club = Club.objects.get(pk=current.club_id)
        user_ids = set(_plain(Membership).filter(club_id=club.pk).values_list("user_id", flat=True))
        user_ids.add(current.visitor_id)
        if (
            User.objects.filter(pk__in=user_ids, is_staff=True).exists()
            or User.objects.filter(pk__in=user_ids, is_superuser=True).exists()
        ):
            raise PurgeRefused("A sandbox user is staff.")
        if _plain(Membership).filter(user_id__in=user_ids).exclude(club_id=club.pk).exists():
            raise PurgeRefused("A sandbox user belongs to another club.")
        rows = collect_rows(club, user_ids)
        total = delete_rows(rows)
    logger.info("Purged sandbox slot %s: %s rows in %s tables", sandbox.slot, total, len(rows))
    return total
