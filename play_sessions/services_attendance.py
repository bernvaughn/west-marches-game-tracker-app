"""Service functions for attendance feature (P5, P6, P14, P15)."""

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from accounts import activity
from accounts.models import Membership
from player_characters.classes import prefetch_classes
from player_characters.models import Character

from . import core
from .models import (
    AttendanceChange,
    AttendanceHint,
    PlayerRSVP,
    PlaySession,
    SessionAttendance,
)
from .tables import default_table

ANSWER_STATUS = {
    PlayerRSVP.Answer.YES: "success",
    PlayerRSVP.Answer.MAYBE: "warning",
    PlayerRSVP.Answer.NO: "danger",
}


def attendance_history(session, club, limit=20):
    """Return the latest AttendanceChange rows with times in the club zone."""
    changes = (
        AttendanceChange.objects.filter(session=session)
        .select_related("character", "changed_by")
        .order_by("-changed_at")[:limit]
    )
    return [
        {
            "change": change,
            "when": core.to_club_local(club, change.changed_at),
        }
        for change in changes
    ]


def _session_over(session):
    """Return True if the session has ended.

    Effective end is ends_at, or starts_at when ends_at is not set.
    """
    now = timezone.now()
    effective_end = session.ends_at or session.starts_at
    return effective_end <= now


def active_characters(club, session=None):
    """Return active characters for a club, ordered by name.

    Uses select_related to fetch owner and user in one query.
    Filters by core.character_is_active.

    If session is given and the session is over, characters that already have
    a SessionAttendance row for that session are kept too. A character who died
    or was archived after playing stays listed on that past session's pages,
    so old attendance and history do not change.
    """
    qs = prefetch_classes(Character.objects.for_club(club).select_related("owner__user"))
    chars = [c for c in qs if core.character_is_active(c)]
    if session is not None and _session_over(session):
        attended_pks = set(
            SessionAttendance.objects.filter(session=session).values_list("character_id", flat=True)
        )
        for c in qs:
            left_later = (
                c.owner is not None
                and c.owner.deactivated_at is not None
                and c.owner.deactivated_at > session.starts_at
                and not (c.is_archived or c.is_dead)
            )
            if (c.pk in attended_pks or left_later) and c not in chars:
                chars.append(c)
    return chars


def _members_and_characters(club, session=None):
    """Return active characters grouped by their owning membership.

    Returns (members, owner_to_chars): membership objects keyed by id, and
    member id to list of active characters.
    """
    owner_to_chars = {}
    for char in active_characters(club, session=session):
        owner_to_chars.setdefault(char.owner_id, []).append(char)
    members = {
        m.id: m
        for m in Membership.objects.for_club(club)
        .filter(id__in=owner_to_chars.keys())
        .select_related("user")
    }
    return members, owner_to_chars


def who_is_coming(session):
    """Return grouped RSVP data for the "Who is coming" section.

    Members (not characters) are grouped by their PlayerRSVP answer: yes,
    maybe, no. Members who have not answered are listed separately. Each
    member's active characters are shown as a plain-text hint next to the name.

    Returns a dict with:
    - "groups": list of (answer_label, [rows]) for yes, maybe, no
    - "unanswered": list of member rows
    - "hinted_pks": character PKs that have an AttendanceHint
    """
    members, owner_to_chars = _members_and_characters(session.club, session)
    if not owner_to_chars:
        return {"groups": [], "unanswered": [], "hinted_pks": []}

    status = activity.statuses(session.club, members.values())
    rsvp_map = {
        r.member_id: r
        for r in PlayerRSVP.objects.filter(session=session).select_related("member__user")
    }
    hinted_pks = list(
        AttendanceHint.objects.filter(session=session).values_list("character_id", flat=True)
    )

    member_rows = []
    for member_id, chars in owner_to_chars.items():
        member = members.get(member_id)
        if member is None:
            continue
        rsvp = rsvp_map.get(member_id)
        member_rows.append(
            {
                "member": member,
                "status": status[member_id],
                "player_name": str(member.user),
                "characters": chars,
                "character_names": ", ".join(char.name for char in chars),
                "answer": rsvp.answer if rsvp else None,
                "answer_label": rsvp.get_answer_display() if rsvp else None,
            }
        )
    member_rows.sort(key=lambda row: (activity.ORDER[row["status"]], row["player_name"]))

    answer_order = [
        (PlayerRSVP.Answer.YES, "Yes"),
        (PlayerRSVP.Answer.MAYBE, "Maybe"),
        (PlayerRSVP.Answer.NO, "No"),
    ]
    groups = []
    answered_member_ids = set()
    for answer_value, answer_label in answer_order:
        rows = [row for row in member_rows if row["answer"] == answer_value]
        if rows:
            answered_member_ids.update(row["member"].id for row in rows)
            groups.append((answer_label, rows))

    unanswered = [row for row in member_rows if row["member"].id not in answered_member_ids]

    return {
        "groups": groups,
        "unanswered": unanswered,
        "hinted_pks": hinted_pks,
    }


def attendance_rows(session, club):
    """Return attendance rows for the attendance page.

    Starts from the members who answered yes. One row per member, listing that
    member's active characters as checkboxes. None are ticked at first unless an
    existing attendance row or an AttendanceHint says otherwise.

    Each row:
    - "member", "player_name": the member
    - "characters": list of {"character", "checked"} dicts
    - "answer"/"answer_label"/"answer_status": the member's RSVP answer

    Sorted by member name.
    """
    active = active_characters(club, session)
    if not active:
        return []

    active_pks = {c.pk for c in active}
    yes_member_ids = set(
        PlayerRSVP.objects.filter(session=session, answer=PlayerRSVP.Answer.YES).values_list(
            "member_id", flat=True
        )
    )

    _, owner_to_chars = _members_and_characters(club, session)

    att_qs = SessionAttendance.objects.filter(
        session=session,
        character__in=list(active_pks),
    ).select_related("character")
    att_map = {a.character_id: a for a in att_qs}

    hinted_pks = set(
        AttendanceHint.objects.filter(session=session, character__in=list(active_pks)).values_list(
            "character_id", flat=True
        )
    )

    rsvp_map = {
        r.member_id: r
        for r in PlayerRSVP.objects.filter(session=session, member_id__in=yes_member_ids)
    }

    members = {
        m.id: m
        for m in Membership.objects.for_club(club)
        .filter(id__in=yes_member_ids)
        .select_related("user")
    }

    status = activity.statuses(club, members.values())
    rows = []
    for member_id in yes_member_ids:
        member = members.get(member_id)
        if member is None:
            continue
        rsvp = rsvp_map.get(member_id)
        char_rows = []
        for char in owner_to_chars.get(member_id, []):
            att = att_map.get(char.pk)
            if att is not None:
                checked = att.played
            else:
                checked = char.pk in hinted_pks
            char_rows.append(
                {
                    "character": char,
                    "checked": checked,
                }
            )
        rows.append(
            {
                "member": member,
                "status": status[member_id],
                "player_name": str(member.user),
                "characters": char_rows,
                "answer": rsvp.answer if rsvp else None,
                "answer_label": rsvp.get_answer_display() if rsvp else None,
                "answer_status": ANSWER_STATUS.get(rsvp.answer, "neutral") if rsvp else "neutral",
            }
        )

    rows.sort(key=lambda row: (activity.ORDER[row["status"]], row["player_name"]))
    return rows


class SeatTaken(ValueError):
    """Raised when a ticked character is seated at another table."""


def _seated_elsewhere(session, table):
    """Return {character_id: table} for played rows seated at another table.

    A played row with no table counts as the default table.
    """
    default = default_table(session)
    rows = SessionAttendance.objects.filter(session=session, played=True).select_related(
        "table__gm"
    )
    elsewhere = {}
    for row in rows:
        seat = row.table if row.table_id else default
        if seat.pk != table.pk:
            elsewhere[row.character_id] = seat
    return elsewhere


def save_table_attendance(table, selected_ids, by, *, strict=True, also_ids=()):
    """Seat the ticked characters at a table.

    Scope: characters of members who answered yes, plus characters already
    seated at this table, minus characters seated at another table. Characters in also_ids
    join the scope even when their player did not say yes (an approved table update). Rows
    outside the scope are never written. A ticked character seated at another
    table raises SeatTaken and names that table's GM; with strict=False it is
    skipped instead.

    The first save of a table writes no AttendanceChange rows. Later saves
    write one per changed row. Sends attendance_saved once with the changed
    characters, and returns them.
    """
    session = table.session
    active = active_characters(session.club, session)
    active_pks = {c.pk for c in active}
    selected_ids = {pk for pk in selected_ids if pk in active_pks}

    elsewhere = _seated_elsewhere(session, table)
    taken = selected_ids & set(elsewhere)
    if taken and strict:
        char = next(c for c in active if c.pk == min(taken))
        seat = elsewhere[char.pk]
        if seat.is_default or not seat.gm_id:
            raise SeatTaken(f"{char.name} plays at the club table. Untick them there first.")
        raise SeatTaken(
            f"{char.name} plays at {seat.gm}'s table. {seat.gm} must untick them first."
        )
    selected_ids -= set(elsewhere)

    yes_member_ids = set(
        PlayerRSVP.objects.filter(session=session, answer=PlayerRSVP.Answer.YES).values_list(
            "member_id", flat=True
        )
    )
    seat_here = Q(table=table)
    if table.is_default:
        seat_here |= Q(table__isnull=True)
    seated_here = set(
        SessionAttendance.objects.filter(seat_here, session=session, played=True).values_list(
            "character_id", flat=True
        )
    )
    scope = [
        c
        for c in active
        if c.pk not in elsewhere
        and (c.owner_id in yes_member_ids or c.pk in seated_here or c.pk in also_ids)
    ]

    first_save = not session.attendance.filter(seat_here).exists()
    existing_rows = {a.character_id: a for a in session.attendance.all()}
    changed_characters = []

    with transaction.atomic():
        for char in scope:
            new_played = char.pk in selected_ids
            new_table = table if new_played else None
            existing = existing_rows.get(char.pk)

            if existing:
                old_played = existing.played
                if old_played != new_played:
                    existing.played = new_played
                    existing.table = new_table
                    existing.confirmed_by = by
                    existing.confirmed_at = timezone.now()
                    existing.save()
                    if not first_save:
                        AttendanceChange.objects.create(
                            session=session,
                            character=char,
                            old_played=old_played,
                            new_played=new_played,
                            changed_by=by,
                        )
                    changed_characters.append(char)
                elif new_played and existing.table_id != table.pk:
                    existing.table = table
                    existing.save(update_fields=["table"])
            else:
                SessionAttendance.objects.create(
                    session=session,
                    character=char,
                    played=new_played,
                    table=new_table,
                    confirmed_by=by,
                    confirmed_at=timezone.now(),
                )
                if not first_save:
                    AttendanceChange.objects.create(
                        session=session,
                        character=char,
                        old_played=None,
                        new_played=new_played,
                        changed_by=by,
                    )
                changed_characters.append(char)

        # Hints only pre-tick the checkbox: once attendance is confirmed they
        # are removed and never become SessionAttendance rows.
        AttendanceHint.objects.filter(session=session, character__in=[c.pk for c in scope]).delete()

    core.attendance_saved.send(
        sender=PlaySession,
        session=session,
        characters=changed_characters,
        by=by,
    )

    return changed_characters


def save_attendance(session, selected_ids, by, club):
    """Save attendance for a session at its default (club) table.

    Returns the Character instances whose attendance was written or changed.
    Characters seated at another table are left alone. See
    save_table_attendance for the scope and the first-save rules.
    """
    return save_table_attendance(default_table(session), selected_ids, by, strict=False)


def set_player_rsvp(session, member, answer, by):
    """Create or update a per-player (member) RSVP for a session.

    Args:
        session: PlaySession instance.
        member: Membership instance answering.
        answer: One of "yes", "maybe", "no".
        by: User who is answering (may be different from the member's user).

    Returns:
        The created/updated PlayerRSVP instance.

    Raises:
        ValueError: if answer is not a valid choice.
    """
    if answer not in PlayerRSVP.Answer.values:
        raise ValueError(f"Invalid RSVP answer: {answer}")

    rsvp, _ = PlayerRSVP.objects.update_or_create(
        session=session,
        member=member,
        defaults={"answer": answer, "answered_by": by, "answered_at": timezone.now()},
    )
    return rsvp
