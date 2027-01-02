"""Views for attendance feature (P5, P6, P14, P15)."""

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse, HttpResponseBadRequest
from django.shortcuts import redirect, render
from django.template.loader import render_to_string
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.models import Membership
from accounts.permissions import admin_or_gm_required, club_member_required
from accounts.scoping import club_get_object_or_404
from player_characters.models import Character

from .. import core, tables
from ..attendance_forms import AddMemberForm, AttendanceForm, RsvpForMemberForm
from ..models import AttendanceHint, PlayerRSVP, PlaySession
from ..rsvp_awards import pay_due_rsvp_points
from ..services_attendance import (
    SeatTaken,
    _seated_elsewhere,
    attendance_history,
    attendance_rows,
    save_table_attendance,
    seated_maybe_member_ids,
    set_player_rsvp,
)
from ..table_access import table_runner_required


def _mark_all_ids(rows):
    """Return the pks that "Mark everyone who said yes" ticks.

    A member who plays at another table, or runs this one as guest GM, is skipped.
    Otherwise tick the listed characters that are hinted or already seated here.
    A member who named none but has exactly one living character gets that one
    ticked. A member with several and no pick is returned in `unnamed`.
    """
    ids = set()
    unnamed = []
    for row in rows:
        living = [cr for cr in row["characters"] if core.character_is_active(cr["character"])]
        if any(cr["seat"] is not None or cr["own"] for cr in living):
            continue
        if row["answer"] != PlayerRSVP.Answer.YES:
            ids.update(
                cr["character"].pk for cr in row["characters"] if cr["checked"] and cr["tickable"]
            )
            continue
        listed = [cr for cr in row["characters"] if cr["tickable"]]
        named = [cr for cr in listed if cr["checked"]]
        if named:
            ids.update(cr["character"].pk for cr in named)
        elif len(living) == 1 and living[0]["tickable"]:
            ids.add(living[0]["character"].pk)
        elif any(cr["tickable"] for cr in living):
            unnamed.append(row)
    return ids, unnamed


ADDED_KEY = "attendance_added"


def listed_maybe_ids(request, session):
    """Return ids of Maybe members to list: added this visit, or already seated."""
    stored = request.session.get(ADDED_KEY, {}).get(str(session.pk), [])
    still_maybe = set(
        PlayerRSVP.objects.filter(
            session=session, member_id__in=stored, answer=PlayerRSVP.Answer.MAYBE
        ).values_list("member_id", flat=True)
    )
    return still_maybe | seated_maybe_member_ids(session)


def forget_added(request, session):
    """Drop the members added at attendance for this session."""
    added = request.session.get(ADDED_KEY)
    if added and added.pop(str(session.pk), None) is not None:
        request.session[ADDED_KEY] = added


def add_members(request, session, members):
    """Keep Maybe answers and mark the other selected members as attending."""
    maybe = set(
        PlayerRSVP.objects.filter(
            session=session, member__in=members, answer=PlayerRSVP.Answer.MAYBE
        ).values_list("member_id", flat=True)
    )
    if maybe:
        added = dict(request.session.get(ADDED_KEY, {}))
        key = str(session.pk)
        added[key] = sorted(maybe.union(added.get(key, [])))
        request.session[ADDED_KEY] = added
    for member in members:
        if member.pk not in maybe:
            set_player_rsvp(session, member, PlayerRSVP.Answer.YES, request.user)
    if len(members) > len(maybe):
        pay_due_rsvp_points(request.club)


def add_member_from_post(request, session, form, *, can_add):
    """Return the newly listed member ID so their characters keep their default ticks."""
    club = request.club
    if not can_add:
        raise PermissionDenied("Only a game master can add a member.")
    member_id = request.POST.get("add_member")
    if not member_id:
        messages.error(request, "Choose a member first.")
        return None
    try:
        member = Membership.objects.for_club(club).get(pk=member_id)
    except (Membership.DoesNotExist, ValueError, TypeError):
        member = None
    if member is None:
        messages.error(request, "That member is not in this club.")
    elif PlayerRSVP.objects.filter(
        session=session, member=member, answer=PlayerRSVP.Answer.YES
    ).exists():
        messages.info(request, f"{member.user} is already marked as attending.")
    elif (
        form.fields["add_member"].queryset.filter(pk=member_id).exists()
        and PlayerRSVP.objects.filter(
            session=session, member=member, answer=PlayerRSVP.Answer.MAYBE
        ).exists()
    ):
        added = dict(request.session.get(ADDED_KEY, {}))
        ids = list(added.get(str(session.pk), []))
        if member.pk not in ids:
            ids.append(member.pk)
        added[str(session.pk)] = ids
        request.session[ADDED_KEY] = added
        messages.success(request, f"{member.user} added. Their answer stays Maybe.")
        return member.pk
    elif form.fields["add_member"].queryset.filter(pk=member_id).exists():
        set_player_rsvp(session, member, PlayerRSVP.Answer.YES, request.user)
        pay_due_rsvp_points(club)
        messages.success(request, f"{member.user} added as attending.")
        return member.pk
    else:
        messages.error(request, "That member cannot be added as attending.")


@table_runner_required
def attendance(request, club_slug, pk):
    """Attendance page for one table: the GM ticks which yes characters played.

    GET: one big tappable row per character. Characters seated at another table show
    a line naming that GM and cannot be ticked.
    POST: add a member as attending, tick everyone who said yes (no save), or save
    the ticked characters as SessionAttendance rows at this table.
    """
    session = club_get_object_or_404(request, PlaySession, pk=pk)
    club = request.club
    table = request.table
    session_started = session.starts_at <= timezone.now()
    attendance_confirmed = session.attendance.exists()
    hinted_pks = set(
        AttendanceHint.objects.filter(session=session).values_list("character_id", flat=True)
    )
    can_add = core.can_manage_sessions(request.user, club)
    guest_user_id = table.gm_id if table.gm_is_guest else None

    # Older pages submitted add_member alone. In the shared form a GM can
    # choose a member and still press Save or Mark everyone instead.
    adding = "add" in request.POST or (
        bool(request.POST.get("add_member"))
        and not any(key in request.POST for key in ("save", "confirm_empty", "mark_all"))
    )
    added_pk = None
    also = listed_maybe_ids(request, session)
    if adding:
        add_form = AddMemberForm(club, session, also_member_ids=also)
        added_pk = add_member_from_post(request, session, add_form, can_add=can_add)
        also = listed_maybe_ids(request, session)
    rows = attendance_rows(session, club, also_member_ids=also)
    elsewhere = _seated_elsewhere(session, table)
    for row in rows:
        own = guest_user_id is not None and row["member"].user_id == guest_user_id
        for cr in row["characters"]:
            cr["seat"] = elsewhere.get(cr["character"].pk)
            cr["own"] = own
            cr["tickable"] = cr["seat"] is None and not own
    own_pks = {cr["character"].pk for row in rows for cr in row["characters"] if cr["own"]}

    posted_ids = None
    confirm_empty = False
    # Show the updated picker with no member selected after an add attempt.
    data = request.POST if request.method == "POST" and not adding else None
    form = AttendanceForm(club, session, data, table=table, also_member_ids=also)
    if request.method == "POST":
        if request.POST.get("mark_all"):
            posted_ids, unnamed = _mark_all_ids(rows)
            for row in unnamed:
                row["needs_pick"] = True
            message = f"Ticked {len(posted_ids)} character{'' if len(posted_ids) == 1 else 's'}."
            if unnamed:
                message += (
                    f" {len(unnamed)} player{'' if len(unnamed) == 1 else 's'}"
                    " named no character: pick theirs below."
                )
            messages.info(request, message + " Check the list, then save.")
        else:
            posted_ids = set()
            for key in request.POST:
                if key.startswith("members-"):
                    posted_ids.update(int(v) for v in request.POST.getlist(key) if v.isdigit())
            if not adding and form.is_valid():
                selected_ids = set()
                for name in form.member_field_names():
                    for char in form.cleaned_data.get(name) or []:
                        selected_ids.add(char.pk)
                selected_ids -= own_pks
                if (
                    not selected_ids
                    and not request.POST.get("confirm_empty")
                    and any(cr["tickable"] for row in rows for cr in row["characters"])
                    and not tables.table_characters(table).exists()
                ):
                    confirm_empty = True
                else:
                    try:
                        save_table_attendance(
                            table, selected_ids, request.user, also_member_ids=also
                        )
                    except SeatTaken as error:
                        messages.error(request, str(error))
                    else:
                        forget_added(request, session)
                        messages.success(request, "Attendance saved.")
                        return redirect(
                            "play_sessions:session_detail", club_slug=club.slug, pk=session.pk
                        )
            elif not adding:
                messages.error(
                    request,
                    "Some ticked characters cannot be seated at this table. Check the list.",
                )

    if posted_ids is not None:
        for row in rows:
            if row["member"].pk == added_pk:
                continue
            for cr in row["characters"]:
                cr["checked"] = cr["character"].pk in posted_ids and cr["tickable"]

    table_list = list(tables.tables_for(session))
    context = {
        "session": session,
        "club": club,
        "table": table,
        "page_title": (
            f"Take attendance: {table.label}" if len(table_list) > 1 else "Take attendance"
        ),
        "show_table_name": len(table_list) > 1,
        "can_add": can_add,
        "rows": rows,
        "form": form,
        "history": attendance_history(session, club),
        "session_started": session_started,
        "attendance_confirmed": attendance_confirmed,
        "hinted_pks": hinted_pks,
        "confirm_empty": confirm_empty,
    }
    return render(request, "play_sessions/attendance.html", context)


@require_POST
@admin_or_gm_required
def rsvp_for(request, club_slug, pk):
    """GM/admin sets a per-player RSVP for any club member.

    No start-time lock: GM and admin may answer any time.
    Redirects to session detail with a message.
    """
    session = club_get_object_or_404(request, PlaySession, pk=pk)
    club = request.club

    form = RsvpForMemberForm(club, request.POST)
    if form.is_valid():
        member = form.cleaned_data["member"]
        set_player_rsvp(session, member, form.cleaned_data["answer"], request.user)
        pay_due_rsvp_points(club)
        messages.success(request, f"RSVP set to {form.cleaned_data['answer']} for {member.user}.")
    else:
        messages.error(
            request, "The RSVP did not save. Pick a player and an answer, then try again."
        )

    return redirect("play_sessions:session_detail", club_slug=club.slug, pk=session.pk)


@require_POST
@club_member_required
def bringing(request, club_slug, pk):
    """Player hints they are bringing a character to the session.

    Creates an AttendanceHint that pre-ticks the attendance checkbox for the GM.
    Never creates a SessionAttendance row. Only allowed after the session has
    started and before attendance is confirmed.
    """
    session = club_get_object_or_404(request, PlaySession, pk=pk)
    club = request.club

    if session.starts_at > timezone.now():
        return HttpResponseBadRequest("The session has not started yet.")
    if session.attendance.exists():
        return HttpResponseBadRequest("Attendance has already been confirmed.")

    character_id = request.POST.get("character")
    if not character_id:
        return HttpResponseBadRequest("No character selected.")
    try:
        character = club_get_object_or_404(request, Character, pk=character_id)
    except (ValueError, TypeError):
        return HttpResponseBadRequest("No character selected.")

    membership = request.membership
    is_owner = membership is not None and character.owner_id == membership.id
    if not (is_owner or core.can_manage_sessions(request.user, club)):
        raise PermissionDenied("You can only hint for your own characters.")
    if not core.character_is_active(character):
        return HttpResponseBadRequest("That character is not active.")

    if request.POST.get("remove"):
        AttendanceHint.objects.filter(session=session, character=character).delete()
    else:
        AttendanceHint.objects.get_or_create(session=session, character=character)

    hinted_pks = set(
        AttendanceHint.objects.filter(session=session).values_list("character_id", flat=True)
    )

    html = render_to_string(
        "play_sessions/_bringing_button.html",
        {
            "session": session,
            "character": character,
            "hinted_pks": hinted_pks,
            "compact": bool(request.POST.get("compact")),
        },
        request=request,
    )
    return HttpResponse(html)
