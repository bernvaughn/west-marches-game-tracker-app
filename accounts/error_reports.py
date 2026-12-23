"""File a site feedback row for each unhandled server error (HTTP 500).

Django sends got_request_exception only for an exception that becomes a 500.
Nothing here may raise, and nothing here stores a secret.
"""

import hashlib
import logging
import re
import sys
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.db import connection, transaction
from django.db.models import F
from django.utils import timezone

logger = logging.getLogger(__name__)

HOURLY_LIMIT = 20
MESSAGE_MAX = 200
BODY_MAX = 500

_EMAIL = re.compile(r"[^\s@]+@[^\s@]+")
_LONG_RUN = re.compile(r"[A-Za-z0-9_-]{20,}")
_LONG_SEGMENT = re.compile(r"[A-Za-z0-9_.:-]{20,}")
_SECRET_AFTER = {"join", "welcome", "confirm", "rsvp", "unsubscribe", "reset"}
_CLUB_PATH = re.compile(r"^/c/([^/]+)/")


def file_error_report(sender=None, request=None, **kwargs):
    try:
        _file(request)
    except Exception:
        logger.exception("Could not file an error report")


def _place(tb):
    """Return (relative file, line, function) for the innermost frame in our code."""
    base = Path(settings.BASE_DIR).resolve()
    frames = []
    while tb is not None:
        code = tb.tb_frame.f_code
        frames.append((code.co_filename, tb.tb_lineno, code.co_name))
        tb = tb.tb_next
    if not frames:
        return "unknown", 0, "unknown"
    chosen = frames[-1]
    for frame in reversed(frames):
        path = Path(frame[0])
        parts = path.parts
        if ".venv" in parts or "site-packages" in parts:
            continue
        try:
            path.resolve().relative_to(base)
        except ValueError:
            continue
        chosen = frame
        break
    try:
        rel = str(Path(chosen[0]).resolve().relative_to(base))
    except ValueError:
        rel = Path(chosen[0]).name
    return rel, chosen[1], chosen[2]


def _clean_message(exc, request):
    text = str(exc)
    values = set()
    if request is not None:
        for source in (request.GET, request.POST, request.COOKIES):
            try:
                items = (
                    source.lists()
                    if hasattr(source, "lists")
                    else [(k, [v]) for k, v in source.items()]
                )
            except Exception:
                continue
            for _key, vals in items:
                values.update(v for v in vals if isinstance(v, str) and len(v) >= 4)
    for value in sorted(values, key=len, reverse=True):
        text = text.replace(value, "[removed]")
    text = _EMAIL.sub("[removed]", text)
    return _LONG_RUN.sub("[removed]", text)[:MESSAGE_MAX]


def _clean_path(path):
    segments = path.split("/")
    out = []
    hide_next = False
    for i, seg in enumerate(segments):
        if hide_next and seg:
            out.append("[token]")
            hide_next = False
            continue
        if _LONG_SEGMENT.fullmatch(seg) or _LONG_SEGMENT.search(seg):
            out.append("[token]")
        elif seg.endswith(".ics") and i > 0 and segments[i - 1] == "feed":
            out.append("[token]")
        else:
            out.append(seg)
        if seg in _SECRET_AFTER:
            hide_next = True
    return "/".join(out)[:500]


def _file(request):
    if settings.DEMO_MODE:
        return
    exc = sys.exc_info()[1]
    if exc is None:
        return
    if connection.in_atomic_block and connection.needs_rollback:
        logger.warning("Error report skipped: the transaction needs a rollback")
        return

    from .models import Club

    rel, line, func = _place(exc.__traceback__)
    key = hashlib.sha256(f"{type(exc).__name__}|{rel}|{line}".encode()).hexdigest()
    message = _clean_message(exc, request)
    method = getattr(request, "method", "") or ""
    path = _clean_path(getattr(request, "path", "") or "")
    version = str(settings.APP_VERSION)[:40]
    now = timezone.now()
    club = None
    match = _CLUB_PATH.match(getattr(request, "path", "") or "")
    if match:
        club = Club.objects.filter(slug=match.group(1)).first()
    body = (
        f"{type(exc).__name__}: {message}\nat {rel}:{line} in {func}\n{method} {path}\n"
        f"Version {version}"
    )[:BODY_MAX]

    _save(key, body, path, club, version, now)


def file_empty_mcp_response(request, *, club, method, tool):
    """File one error report for an MCP call that got no response. Never raises."""
    try:
        if settings.DEMO_MODE:
            return
        if connection.in_atomic_block and connection.needs_rollback:
            logger.warning("Error report skipped: the transaction needs a rollback")
            return
        method, tool = (method or "")[:100], (tool or "")[:100]
        key = hashlib.sha256(f"NoMcpResponse|{method}|{tool}".encode()).hexdigest()
        path = _clean_path(getattr(request, "path", "") or "")
        version = str(settings.APP_VERSION)[:40]
        body = (
            f"MCP call got no response\nmethod {method or '-'}, tool {tool or '-'}\n"
            f"POST {path}\nVersion {version}"
        )[:BODY_MAX]
        _save(key, body, path, club, version, timezone.now())
    except Exception:
        logger.exception("Could not file an error report")


def _save(key, body, path, club, version, now):
    from .models import SiteFeedback

    def bump(row):
        SiteFeedback.objects.filter(pk=row.pk).update(
            error_count=F("error_count") + 1, last_seen=now
        )

    with transaction.atomic():
        old = (
            SiteFeedback.objects.filter(source=SiteFeedback.Source.ERROR, error_key=key)
            .order_by("-created", "-pk")
            .first()
        )
        closed = old is not None and old.status == SiteFeedback.Status.CLOSED
        if old is not None and (not closed or old.app_version == version):
            bump(old)
            return
        recent = SiteFeedback.objects.filter(
            source=SiteFeedback.Source.ERROR, created__gte=now - timedelta(hours=1)
        ).count()
        if recent >= HOURLY_LIMIT:
            if old is not None:
                bump(old)
            else:
                logger.warning("Error report limit reached; no report filed for %s", key)
            return
        SiteFeedback.objects.create(
            kind=SiteFeedback.Kind.BUG,
            source=SiteFeedback.Source.ERROR,
            body=body,
            page_url=path,
            club=club,
            error_key=key,
            error_count=1,
            last_seen=now,
            app_version=version,
            previous_report=old if closed else None,
        )
