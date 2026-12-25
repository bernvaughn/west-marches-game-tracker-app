"""Add and remove a table on the session page."""

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.http import Http404
from django.shortcuts import redirect
from django.urls import reverse
from django.views.decorators.http import require_POST

from accounts.names import person_name
from accounts.permissions import club_member_required, is_club_admin
from accounts.scoping import club_get_object_or_404

from .. import core, tables
from ..models import PlaySession, SessionTable, TableUpdate
from ..tables_forms import ME, AddTableForm, GuestForm

HAS_TABLE = "You already have a table in this session."
GUEST_HAS_TABLE = "That person already has a table in this session."
NOT_REMOVABLE = "Take the seats off first. A table with seats, a wrap-up or a pending update stays."


def can_add_table(user, session):
    """A GM or club admin who can name at least one runner, in a session that is not cancelled."""
    if session.cancelled or not core.can_manage_sessions(user, session.club):
        return False
    return AddTableForm(session=session, user=user).has_choice


def removable(table):
    """True when the table has no seats, no wrap-up and no pending update."""
    return not (
        table.seats.exists()
        or table.wrapups.exists()
        or table.updates.filter(status=TableUpdate.Status.PENDING).exists()
    )


def _may_remove(user, table):
    """A guest table goes to a GM or club admin. Another table goes to its GM or a club admin."""
    if table.gm_is_guest:
        return core.can_manage_sessions(user, table.session.club)
    owner = table.gm_id is not None and table.gm_id == user.pk
    return owner or is_club_admin(user, table.session.club)


def can_remove_table(user, table):
    """Only the table's GM or a club admin, and only while it is empty."""
    if table.is_default or not user.is_authenticated:
        return False
    return _may_remove(user, table) and removable(table)


def can_change_guest(user, table):
    """A GM or club admin may change or remove a guest while the table is not Done."""
    if table.is_default or not user.is_authenticated:
        return False
    if table.gm_id is not None and not table.gm_is_guest:
        return False
    if not core.can_manage_sessions(user, table.session.club):
        return False
    return tables.table_state(table) != tables.DONE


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
    form = AddTableForm(request.POST, session=session, user=request.user)
    runner = request.POST.get("runner") or ME
    if runner == ME and tables.my_table(request.user, session) is not None:
        messages.error(request, HAS_TABLE)
        return _back(request, session)
    if not form.is_valid():
        messages.error(request, "That table name or runner is not valid.")
        return _back(request, session)
    who = form.cleaned_data["runner"]
    other = who != ME
    guest = other and form.runner_is_guest
    try:
        with transaction.atomic():
            SessionTable.objects.create(
                session=session,
                gm=who if other else request.user,
                gm_is_guest=guest,
                name=form.cleaned_data["name"],
                created_by=request.user,
            )
    except IntegrityError:
        messages.error(request, GUEST_HAS_TABLE if other else HAS_TABLE)
        return _back(request, session)
    if guest:
        messages.success(request, f"{person_name(who)} runs this table as a guest GM.")
    elif other:
        messages.success(request, f"{person_name(who)} runs this table.")
    else:
        messages.success(request, "Your table is added.")
    return _back(request, session)


def _get_table(session, table_pk):
    try:
        return SessionTable.objects.select_related("session__club", "gm").get(
            session=session, pk=table_pk
        )
    except SessionTable.DoesNotExist:
        raise Http404("No such table") from None


@club_member_required
@require_POST
def table_guest(request, club_slug, pk, table_pk):
    session = club_get_object_or_404(request, PlaySession, pk=pk)
    table = _get_table(session, table_pk)
    if table.is_default or not core.can_manage_sessions(request.user, request.club):
        raise PermissionDenied
    if table.gm_id is not None and not table.gm_is_guest:
        raise PermissionDenied
    if tables.table_state(table) == tables.DONE:
        messages.error(request, "This table is done. You cannot change its guest.")
        return _back(request, session)
    form = GuestForm(request.POST, session=session, current=table.gm)
    if not form.is_valid():
        messages.error(request, "Pick a player of the club.")
        return _back(request, session)
    guest = form.cleaned_data["guest"]
    if guest is None:
        if tables.my_table(request.user, session) not in (None, table):
            messages.error(request, HAS_TABLE)
            return _back(request, session)
        table.gm, table.gm_is_guest = request.user, False
        done = "You took this table over."
    else:
        if guest.pk == table.gm_id:
            return _back(request, session)
        table.gm, table.gm_is_guest = guest, True
        done = f"{guest.display_name or guest.email} runs this table as a guest GM."
    try:
        with transaction.atomic():
            table.save(update_fields=["gm", "gm_is_guest"])
    except IntegrityError:
        messages.error(request, GUEST_HAS_TABLE)
        return _back(request, session)
    messages.success(request, done)
    return _back(request, session)


@club_member_required
@require_POST
def table_remove(request, club_slug, pk, table_pk):
    session = club_get_object_or_404(request, PlaySession, pk=pk)
    table = _get_table(session, table_pk)
    if table.is_default or not _may_remove(request.user, table):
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
