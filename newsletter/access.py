"""Access control for the newsletter app."""

from functools import wraps

from django.db import IntegrityError, transaction
from django.utils import timezone

from mail.models import JobRun
from play_sessions.core import can_manage_sessions


def newsletter_available(club):
    """Return True if the newsletter feature is available for the club.

    Requires both the newsletter and sessions features to be on. club=None is
    True (all features on), matching feature_enabled.
    """
    from accounts.features import feature_enabled

    return feature_enabled(club, "newsletter") and feature_enabled(club, "sessions")


def newsletter_available_decorator(view_func):
    """Decorator for views that require the newsletter feature to be enabled.

    If the feature is off, returns the feature-off page (HTTP 404).
    """

    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        club = getattr(request, "club", None)
        if club is None:
            # Public URLs: resolve club from the request path
            from accounts.models import Club

            slug = kwargs.get("club_slug")
            if slug:
                club = Club.objects.filter(slug=slug).first()

        if club is not None and not newsletter_available(club):
            # Feature is off for this club
            from accounts.features import FEATURES_BY_KEY

            feature = FEATURES_BY_KEY["newsletter"]
            from django.shortcuts import render

            return render(
                request,
                "accounts/feature_off.html",
                {"feature": feature, "club": club},
                status=404,
            )
        return view_func(request, *args, **kwargs)

    return _wrapped_view


def can_manage(user, club):
    """Return True if the user can manage newsletter issues for the club."""
    return can_manage_sessions(user, club)


def get_or_create_draft(session, kind):
    """Get or create a draft newsletter issue for a session and kind.

    Raises ValueError for a cancelled session or a bad kind. Never resets a
    published issue: defaults apply only on creation. Safe under a race.
    Returns (issue, created).
    """
    from .models import NewsletterIssue

    if kind not in NewsletterIssue.Kind.values:
        raise ValueError(f"Unknown newsletter kind: {kind!r}")
    if session.cancelled:
        raise ValueError("Cannot create a newsletter issue for a cancelled session")

    defaults = {
        "club": session.club,
        "status": NewsletterIssue.Status.DRAFT,
        "selection": {"dropped": [], "custom": []},
    }
    try:
        with transaction.atomic():
            return NewsletterIssue.objects.get_or_create(
                session=session, kind=kind, defaults=defaults
            )
    except IntegrityError:
        # Another transaction created the row between get and create. Re-get.
        return NewsletterIssue.objects.get(session=session, kind=kind), False


def release_cutoff():
    """Return the cutoff datetime for the newsletter reminder job.

    Reads the JobRun row newsletter_reminders_since. If the row is missing, it
    is created at now so no backfill is assumed.
    """
    job, _created = JobRun.objects.get_or_create(
        name="newsletter_reminders_since",
        defaults={"last_run_at": timezone.now(), "ok": True, "note": ""},
    )
    return job.last_run_at
