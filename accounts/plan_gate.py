"""A view decorator that shows a "needs Plus" page when the club's plan lacks a feature."""

from functools import wraps

from django.shortcuts import render

from accounts import plan_limits
from accounts.plan_limits import plan_allows


def plan_locked_response(request, label):
    return render(
        request,
        "accounts/plan_locked.html",
        {"title": label, "message": plan_limits.needs_plus_message(label)},
        status=403,
    )


def plan_required(key, label):
    def decorator(view):
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            club = getattr(request, "club", None)
            if club is not None and not plan_allows(club, key):
                return plan_locked_response(request, label)
            return view(request, *args, **kwargs)

        return wrapped

    return decorator
