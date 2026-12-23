"""A request-scoped memo for repeated lookups inside one page load.

The memo is on for GET and HEAD requests only. With no active memo (tests,
commands, MCP tools, POST requests) ``memo()`` just calls ``compute()``.

Rules for keys:

- A key starts with the function name and holds pks, never model objects.
  Example: ``("_membership", user.pk, club.pk)``.
- A key always includes the character or club pk it depends on.

Any ``post_save``, ``post_delete`` or ``m2m_changed`` signal empties the memo.
``QuerySet.update()``, ``bulk_create``, ``bulk_update`` and raw SQL send no
signals, so a GET path that uses them must call ``clear()``.

A streaming body renders after the memo closes, so it computes as normal.
"""

import functools
from contextvars import ContextVar

from django.db.models.signals import m2m_changed, post_delete, post_save

_store: ContextVar[dict | None] = ContextVar("request_memo", default=None)
_MISSING = object()


def is_active() -> bool:
    """Return True while a GET or HEAD request holds a memo."""
    return _store.get() is not None


def has(key) -> bool:
    """Return True when the active memo holds `key`. False when it does not or is off."""
    store = _store.get()
    return store is not None and key in store


def memo(key, compute):
    """Return the stored value for `key`, or call `compute()` and store it."""
    store = _store.get()
    if store is None:
        return compute()
    value = store.get(key, _MISSING)
    if value is _MISSING:
        value = compute()
        store[key] = value
    return value


def request_memo(key_fn):
    """Decorate a function so its result is memoised under `key_fn(*args, **kwargs)`."""

    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            return memo(key_fn(*args, **kwargs), lambda: func(*args, **kwargs))

        return wrapper

    return decorator


def clear() -> None:
    """Empty the active memo. Do nothing when there is none."""
    store = _store.get()
    if store is not None:
        store.clear()


class RequestMemoMiddleware:
    """Open the memo for GET and HEAD requests and close it afterwards."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.method not in ("GET", "HEAD"):
            return self.get_response(request)
        token = _store.set({})
        try:
            return self.get_response(request)
        finally:
            _store.reset(token)


def _clear_on_write(sender, **kwargs):
    clear()


def connect() -> None:
    """Connect the write signals that empty the memo."""
    for signal in (post_save, post_delete, m2m_changed):
        signal.connect(
            _clear_on_write, dispatch_uid=f"request_memo_clear_{signal_name(signal)}", weak=False
        )


def signal_name(signal) -> str:
    return {post_save: "save", post_delete: "delete", m2m_changed: "m2m"}[signal]
