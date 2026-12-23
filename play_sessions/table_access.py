"""Who may run or finalize a session table."""

from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Exists, OuterRef
from django.http import Http404

from accounts.permissions import is_club_admin, is_game_master, membership_in
from accounts.scoping import club_get_object_or_404

from .models import PlaySession, SessionTable, SessionWrapup
from .tables import DONE, default_table, my_table, table_state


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
