"""Add and remove a table on the session page."""

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.http import Http404
from django.shortcuts import redirect
from django.urls import reverse
from django.views.decorators.http import require_POST

from accounts.permissions import club_member_required, is_club_admin
from accounts.scoping import club_get_object_or_404

from .. import core, tables
from ..models import PlaySession, SessionTable, TableUpdate
from ..tables_forms import AddTableForm

HAS_TABLE = "You already have a table in this session."
NOT_REMOVABLE = "Take the seats off first. A table with seats, a wrap-up or a pending update stays."


def can_add_table(user, session):
    """A GM or club admin with no table in a session that is not cancelled."""
    if session.cancelled or not core.can_manage_sessions(user, session.club):
        return False
    return tables.my_table(user, session) is None


def removable(table):
    """True when the table has no seats, no wrap-up and no pending update."""
    return not (
        table.seats.exists()
        or table.wrapups.exists()
        or table.updates.filter(status=TableUpdate.Status.PENDING).exists()
    )


def can_remove_table(user, table):
    """Only the table's GM or a club admin, and only while it is empty."""
    if table.is_default or not user.is_authenticated:
        return False
    owner = table.gm_id is not None and table.gm_id == user.pk
    if not (owner or is_club_admin(user, table.session.club)):
        return False
    return removable(table)


def _back(request, session):
    url = reverse("play_sessions:session_detail", args=[request.club.slug, session.pk])
    return redirect(f"{url}#section-tables")


@club_member_required
@require_POST
def table_add(request, club_slug, pk):
    session = club_get_object_or_404(request, PlaySession, pk=pk)
    if not core.can_manage_sessions(request.user, request.club):
        raise PermissionDenied
    if session.cancelled:
        messages.error(request, "This session is cancelled. You cannot add a table.")
        return _back(request, session)
    if tables.my_table(request.user, session) is not None:
        messages.error(request, HAS_TABLE)
        return _back(request, session)
    form = AddTableForm(request.POST)
    if not form.is_valid():
        messages.error(request, "That table name is not valid.")
        return _back(request, session)
    try:
        with transaction.atomic():
            SessionTable.objects.create(
                session=session,
                gm=request.user,
                name=form.cleaned_data["name"],
                created_by=request.user,
            )
    except IntegrityError:
        messages.error(request, HAS_TABLE)
        return _back(request, session)
    messages.success(request, "Your table is added.")
    return _back(request, session)


@club_member_required
@require_POST
def table_remove(request, club_slug, pk, table_pk):
    session = club_get_object_or_404(request, PlaySession, pk=pk)
    try:
        table = SessionTable.objects.select_related("session__club", "gm").get(
            session=session, pk=table_pk
        )
    except SessionTable.DoesNotExist:
        raise Http404("No such table") from None
    if table.is_default:
        raise PermissionDenied
    owner = table.gm_id is not None and table.gm_id == request.user.pk
    if not (owner or is_club_admin(request.user, request.club)):
        raise PermissionDenied
    if not removable(table):
        messages.error(request, NOT_REMOVABLE)
        return _back(request, session)
    try:
        with transaction.atomic():
            table.delete()
    except ProtectedError:
        messages.error(request, NOT_REMOVABLE)
        return _back(request, session)
    messages.success(request, "The table is removed.")
    return _back(request, session)
