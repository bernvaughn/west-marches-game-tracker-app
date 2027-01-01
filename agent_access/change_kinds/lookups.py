"""Rows loaded in bulk for one bundle page build.

The review page calls each kind's ``diff``. Those helpers look up classes, spells,
items and other rows one query at a time. Inside ``page_build()`` the view loads
every row it needs with one ``in_bulk`` query for each model. The helpers ask
``find()`` first and fall back to their own query when nothing was loaded.
Outside a page build, ``find()`` reports "not loaded" and nothing changes.
"""

from contextlib import contextmanager
from contextvars import ContextVar

_cache: ContextVar[dict | None] = ContextVar("bundle_lookups", default=None)

NOT_LOADED = object()


@contextmanager
def page_build():
    """Hold loaded rows for the length of one page build."""
    token = _cache.set({})
    try:
        yield
    finally:
        _cache.reset(token)


def _key(model, club):
    return (model, club.pk if club is not None else None)


def load(model, pks, club=None) -> None:
    """Load the rows with these ids in one query. A missing row is stored as ``None``."""
    cache = _cache.get()
    if cache is None:
        return
    rows = cache.setdefault(_key(model, club), {})
    wanted = {int(pk) for pk in pks if isinstance(pk, int) and not isinstance(pk, bool)}
    wanted -= rows.keys()
    if not wanted:
        return
    manager = model.objects.for_club(club) if club is not None else model.objects
    found = manager.in_bulk(wanted)
    for pk in wanted:
        rows[pk] = found.get(pk)


def find(model, pk, club=None):
    """The loaded row, ``None`` when it was loaded and is missing, else ``NOT_LOADED``."""
    cache = _cache.get()
    if cache is None:
        return NOT_LOADED
    rows = cache.get(_key(model, club))
    if rows is None or pk not in rows:
        return NOT_LOADED
    return rows[pk]


def get(model, pk, club=None):
    """Like ``find`` but runs the single query when the row was not loaded."""
    row = find(model, pk, club)
    if row is not NOT_LOADED:
        return row
    manager = model.objects.for_club(club) if club is not None else model.objects
    return manager.filter(pk=pk).first()
