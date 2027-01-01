"""Who may run or finalize a session table."""

from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Exists, OuterRef
from django.http import Http404

from accounts.models import Membership
from accounts.permissions import is_club_admin, is_game_master, membership_in
from accounts.scoping import club_get_object_or_404

from .models import PlaySession, SessionTable, SessionWrapup
from .tables import (
    DONE,
    STATE_LABELS,
    WAITING,
    default_table,
    my_table,
    pending_update,
    shown_tables,
    table_link,
    table_state,
)


def _is_guest(user, table):
    return table.gm_is_guest and table.gm_id == user.pk


def can_run_table(user, table):
    if not user.is_authenticated:
        return False
    club = table.session.club
    if is_club_admin(user, club):
        return True
    if _is_guest(user, table):
        return membership_in(user, club.pk) is not None and table_state(table) != DONE
    if table.gm_id == user.pk:
        return is_game_master(user, club)
    if table.is_default:
        return is_game_master(user, club)
    return False


def can_finalize_table(user, table):
    if not user.is_authenticated or _is_guest(user, table):
        return False
    if table.gm_is_guest:
        club = table.session.club
        return is_game_master(user, club) or is_club_admin(user, club)
    return can_run_table(user, table)


def gm_reviewers(table):
    """Return the club GMs who can finalize the table's updates, by the same rule."""
    if table.gm_id is None and not table.is_default and not table.gm_is_guest:
        return []
    members = (
        Membership.objects.current()
        .filter(club=table.session.club, is_game_master=True)
        .select_related("user")
        .order_by("user__display_name", "user_id")
    )
    users = [m.user for m in members]
    if table.gm_is_guest:
        return [u for u in users if u.pk != table.gm_id]
    if table.is_default:
        return users
    return [u for u in users if u.pk == table.gm_id]


def _waiting_label(user, table, update):
    skip = {user.pk, update.proposed_by_id if update else None}
    reviewers = [u for u in gm_reviewers(table) if u.pk not in skip]
    if not reviewers:
        return "Waiting for a club admin"
    names = [u.display_name for u in reviewers if u.display_name]
    if not names or len(names) > 2:
        who = "a GM"
    else:
        who = names[0] if len(names) == 1 else f"{names[0]}, {names[1]}"
    return f"Waiting for {who} or a club admin"


def state_label(user, table, state=None):
    """Return the state text this viewer should see for the table."""
    state = state or table_state(table)
    if state != WAITING:
        return STATE_LABELS[state]
    if can_finalize_table(user, table):
        return "Ready to review"
    return _waiting_label(user, table, pending_update(table))


def guest_tables(user, club):
    """Return the open tables where the user is a guest GM, newest session first."""
    return (
        SessionTable.objects.filter(
            session__club=club,
            session__cancelled=False,
            gm=user,
            gm_is_guest=True,
        )
        .exclude(Exists(SessionWrapup.objects.filter(table=OuterRef("pk"), undone_at__isnull=True)))
        .select_related("session")
        .order_by("-session__starts_at", "-pk")
    )


def resolve_table(request, session):
    """Return the table named by ?table or POST table, else the user's own, else the club table."""
    raw = request.POST.get("table") or request.GET.get("table")
    if raw:
        try:
            return SessionTable.objects.get(session=session, pk=int(raw))
        except (ValueError, SessionTable.DoesNotExist):
            raise Http404("No such table") from None
    return my_table(request.user, session) or default_table(session)


def table_runner_required(view):
    """Resolve request.table for a view with (request, club_slug, pk) and check access."""

    @wraps(view)
    @login_required
    def wrapper(request, club_slug, pk, *args, **kwargs):
        if getattr(request, "club", None) is None:
            raise PermissionDenied
        session = club_get_object_or_404(request, PlaySession, pk=pk)
        table = resolve_table(request, session)
        if not can_run_table(request.user, table):
            raise PermissionDenied
        request.table = table
        return view(request, club_slug, pk, *args, **kwargs)

    return wrapper


def next_table(user, session, current):
    """Return the next open table this user can act on, or None.

    The result is a dict with ``label`` (the button text) and ``url``. A draft table
    counts when the user can run it. A waiting table counts when the user can finalize
    it and it has a pending update to review.
    """
    from django.urls import reverse

    for table in shown_tables(user, session):
        if table.pk == current.pk:
            continue
        state = table_state(table)
        if state == DONE:
            continue
        if state == WAITING:
            update = pending_update(table)
            if update and can_finalize_table(user, table):
                url = reverse(
                    "play_sessions:table_update",
                    args=[session.club.slug, session.pk, update.pk],
                )
                return {"label": f"Review {table.label}", "url": url}
        elif can_run_table(user, table):
            return {"label": f"Wrap up {table.label}", "url": table_link("wrapup", table)}
    return None
