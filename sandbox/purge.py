"""Delete one demo sandbox and every row that belongs to it."""

import logging

from django.apps import apps
from django.db import connection, transaction
from django.db.models.query import QuerySet

from accounts.models import Club, Membership, User
from sandbox import conf
from sandbox.models import DemoSandbox

logger = logging.getLogger(__name__)

CHUNK = 500


class PurgeRefused(RuntimeError):
    """Raised when a purge is not safe."""


def _plain(model):
    """A queryset that skips club-scoped and append-only managers."""
    return QuerySet(model=model)


def _chunks(values):
    values = list(values)
    for start in range(0, len(values), CHUNK):
        yield values[start : start + CHUNK]


def _models():
    return [
        m
        for m in apps.get_models(include_auto_created=True)
        if not m._meta.proxy and m._meta.managed
    ]


def _edges():
    """Return (model, fk attname, target concrete model) for every forward FK."""
    edges = []
    for model in _models():
        for field in model._meta.concrete_fields:
            if field.many_to_one or field.one_to_one:
                edges.append((model, field.attname, field.related_model._meta.concrete_model))
    return edges


def collect_rows(club, user_ids):
    """Return {model: set of pks} for the club, its users and all rows pointing in."""
    rows = {Club: {club.pk}, User: set(user_ids)}
    edges = _edges()
    frontier = {Club: set(rows[Club]), User: set(rows[User])}
    while any(frontier.values()):
        new = {}
        for model, attname, target in edges:
            ids = frontier.get(target)
            if not ids:
                continue
            known = rows.setdefault(model, set())
            for chunk in _chunks(ids):
                found = (
                    _plain(model).filter(**{f"{attname}__in": chunk}).values_list("pk", flat=True)
                )
                for pk in found:
                    if pk not in known:
                        known.add(pk)
                        new.setdefault(model, set()).add(pk)
        frontier = new
    return {model: pks for model, pks in rows.items() if pks}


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
        total = 0
        for model, pks in rows.items():
            for chunk in _chunks(pks):
                _plain(model).filter(pk__in=chunk)._raw_delete(connection.alias)
            total += len(pks)
        connection.check_constraints()
    logger.info("Purged sandbox slot %s: %s rows in %s tables", sandbox.slot, total, len(rows))
    return total
