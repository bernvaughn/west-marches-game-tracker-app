"""Shared closure purge for deleting a whole club (sandbox and archived clubs)."""

from dataclasses import dataclass, field
from datetime import timedelta

from django.apps import apps
from django.conf import settings
from django.db import connection, models, transaction
from django.db.models.query import QuerySet
from django.utils import timezone

from accounts.models import Club
from config import plans

CHUNK = 500


class PurgeRefused(RuntimeError):
    """Raised when a purge is not safe."""


@dataclass
class PurgeCounts:
    deleted: dict = field(default_factory=dict)
    nulled: dict = field(default_factory=dict)

    @property
    def total(self):
        return sum(self.deleted.values())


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


def _edges_full():
    """Return (model, fk attname, target concrete model, on_delete) for every forward FK."""
    edges = []
    for model in _models():
        for field_ in model._meta.concrete_fields:
            if field_.many_to_one or field_.one_to_one:
                edges.append(
                    (
                        model,
                        field_.attname,
                        field_.related_model._meta.concrete_model,
                        field_.remote_field.on_delete,
                    )
                )
    return edges


def _edges():
    """Return (model, fk attname, target concrete model) for every forward FK."""
    return [(m, a, t) for m, a, t, _ in _edges_full()]


def _walk(rows, edges):
    """Grow rows to a fixed point along the given edges."""
    frontier = {model: set(pks) for model, pks in rows.items()}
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
    return rows


def collect_rows(club, user_ids):
    """Return {model: set of pks} for the club, its users and all rows pointing in."""
    from accounts.models import User

    rows = {Club: {club.pk}, User: set(user_ids)}
    _walk(rows, _edges())
    return {model: pks for model, pks in rows.items() if pks}


def delete_rows(rows):
    """Raw-delete the collected rows in chunks. Return the total."""
    total = 0
    for model, pks in rows.items():
        for chunk in _chunks(pks):
            _plain(model).filter(pk__in=chunk)._raw_delete(connection.alias)
        total += len(pks)
    connection.check_constraints()
    return total


def collect_club_rows(club):
    """Return (delete, null) for a club. Accounts are never added to the set."""
    edges_full = _edges_full()
    hard = [(m, a, t) for m, a, t, od in edges_full if od is not models.SET_NULL]
    soft = [(m, a, t) for m, a, t, od in edges_full if od is models.SET_NULL]
    delete = {Club: {club.pk}}
    _walk(delete, hard)
    user_model = apps.get_model(settings.AUTH_USER_MODEL)
    if delete.get(user_model):
        raise PurgeRefused("The purge would delete a user account.")
    for model, pks in delete.items():
        if not pks:
            continue
        for field_ in model._meta.concrete_fields:
            if (
                (field_.many_to_one or field_.one_to_one)
                and field_.related_model._meta.concrete_model is Club
                and _plain(model)
                .filter(pk__in=list(pks))
                .exclude(**{field_.attname: club.pk})
                .exclude(**{f"{field_.attname}__isnull": True})
                .exists()
            ):
                raise PurgeRefused("The purge would delete rows of another club.")
    nulls = {}
    for model, attname, target in soft:
        ids = delete.get(target)
        if not ids:
            continue
        known = delete.get(model, set())
        for chunk in _chunks(ids):
            for pk in (
                _plain(model).filter(**{f"{attname}__in": chunk}).values_list("pk", flat=True)
            ):
                if pk not in known:
                    nulls.setdefault((model, attname), set()).add(pk)
    delete = {m: p for m, p in delete.items() if p}
    return delete, nulls


def _counts(delete, nulls):
    nulled = {}
    for (model, attname), pks in nulls.items():
        nulled[f"{model._meta.label}.{attname}"] = len(pks)
    return PurgeCounts(
        deleted={m._meta.label: len(p) for m, p in delete.items()},
        nulled=nulled,
    )


def club_counts(club):
    """Dry run: return the counts a purge would produce."""
    return _counts(*collect_club_rows(club))


def purge_club(club, *, now=None):
    """Delete a due archived club and everything in it. Return PurgeCounts."""
    now = now or timezone.now()
    cutoff = now - timedelta(days=plans.ARCHIVE_DAYS)
    with transaction.atomic():
        current = (
            Club.objects.select_for_update()
            .filter(
                pk=club.pk,
                archived_at__isnull=False,
                archived_at__lte=cutoff,
                demo_sandbox__isnull=True,
            )
            .first()
        )
        if current is None:
            raise PurgeRefused("The club is not archived, not due, a sandbox or already gone.")
        delete, nulls = collect_club_rows(current)
        for (model, attname), pks in nulls.items():
            for chunk in _chunks(pks):
                _plain(model).filter(pk__in=chunk).update(**{attname: None})
        delete_rows(delete)
    return _counts(delete, nulls)
