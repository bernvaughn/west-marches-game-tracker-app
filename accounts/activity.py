"""Who is new, active, inactive or deactivated in a club. Computed, never stored."""

from django.db.models import Case, F, IntegerField, Max, Q, Value, When
from django.utils import timezone

NEW = "new"
ACTIVE = "active"
INACTIVE = "inactive"
DEACTIVATED = "deactivated"
ORDER = {ACTIVE: 0, NEW: 1, INACTIVE: 2, DEACTIVATED: 3}
SEEN_INTERVAL = timezone.timedelta(hours=1)
NEW_DAYS = timezone.timedelta(days=30)


def _local_date(club, when):
    from play_sessions.core import to_club_local

    return to_club_local(club, when).date()


def touch(membership, club):
    """Record a visit, writing at most once an hour.

    The first write on a new club-local day also keeps the old visit in seen_before_today.
    """
    from accounts.models import Membership

    now = timezone.now()
    previous = membership.last_seen
    if previous is not None and now - previous <= SEEN_INTERVAL:
        return
    fields = {"last_seen": now}
    if previous is not None and _local_date(club, previous) < _local_date(club, now):
        fields["seen_before_today"] = previous
    Membership.objects.filter(pk=membership.pk).update(**fields)
    for name, value in fields.items():
        setattr(membership, name, value)


def last_visit_before_today(membership, club):
    """The latest visit before the club-local today, or None. Runs no query."""
    seen = membership.last_seen
    if seen is not None and _local_date(club, seen) >= _local_date(club, timezone.now()):
        return membership.seen_before_today
    return seen


def completed_session_starts(club):
    """Start times of completed sessions, newest first."""
    from play_sessions.models import PlaySession

    now = timezone.now()
    return list(
        PlaySession.objects.for_club(club)
        .filter(cancelled=False)
        .filter(Q(ends_at__lte=now) | Q(ends_at__isnull=True, starts_at__lte=now))
        .order_by("-starts_at")
        .values_list("starts_at", flat=True)
    )


def _activity(club):
    """Return ({member id: latest activity}, {member ids that have played since joining})."""
    from accounts.models import Membership
    from downtime.models import DowntimePointEntry
    from ledger.models import LedgerEntry
    from play_sessions.models import PlayerRSVP, SessionAttendance, SessionTable

    sources = [
        # Only what the player did: not a GM answering for them, or a buyer at their stall.
        PlayerRSVP.objects.for_club(club)
        .filter(Q(answered_by=F("member__user")) | Q(answered_by__isnull=True))
        .values_list("member_id")
        .annotate(Max("answered_at")),
        LedgerEntry.objects.filter(
            club=club,
            kind__in=[LedgerEntry.Kind.PURCHASE, LedgerEntry.Kind.PLAYER_SHOP],
            created_by=F("character__owner__user"),
        )
        .values_list("character__owner_id")
        .annotate(Max("created")),
        DowntimePointEntry.objects.filter(
            character__club=club, delta__lt=0, created_by=F("character__owner__user")
        )
        .values_list("character__owner_id")
        .annotate(Max("created")),
    ]
    latest, played = {}, set()
    for rows in sources:
        for member_id, when in rows.order_by():
            latest[member_id] = max(when, latest.get(member_id, when))
    attendance = (
        SessionAttendance.objects.for_club(club)
        .filter(played=True)
        .values_list("character__owner_id", "character__owner__created", "session__starts_at")
    )
    for member_id, joined, when in attendance:
        latest[member_id] = max(when, latest.get(member_id, when))
        if joined is not None and when >= joined:
            played.add(member_id)
    tables = list(
        SessionTable.objects.filter(
            session__club=club,
            session__cancelled=False,
            session__starts_at__lte=timezone.now(),
            gm__isnull=False,
        )
        .values_list("gm_id", "session__starts_at")
        .order_by()
    )
    if tables:
        joined = {
            user_id: (pk, created)
            for user_id, pk, created in Membership.objects.for_club(club)
            .filter(user_id__in={gm for gm, _ in tables})
            .values_list("user_id", "pk", "created")
        }
        for gm_id, when in tables:
            if gm_id not in joined:
                continue
            member_id, created = joined[gm_id]
            latest[member_id] = max(when, latest.get(member_id, when))
            if when >= created:
                played.add(member_id)
    return latest, played


def _would_be_new(pk, created, played, now):
    return pk not in played and created > now - NEW_DAYS


def _most_are_new(club, starts, played, now):
    """True when more than half of the active members would show as New."""
    from accounts.models import Membership

    rows = Membership.objects.for_club(club).filter(deactivated_at__isnull=True)
    total = new = 0
    for pk, created in rows.values_list("pk", "created"):
        total += 1
        if _would_be_new(pk, created, played, now) and sum(1 for t in starts if t >= created) < 2:
            new += 1
    return new * 2 > total


def statuses(club, memberships):
    """Return {membership id: status} for the given memberships of one club.

    New is hidden club-wide while more than half of the active members would be New.
    """
    starts = completed_session_starts(club)
    cutoff = starts[1] if len(starts) > 1 else None
    latest, played = _activity(club)
    now = timezone.now()
    hide_new = _most_are_new(club, starts, played, now)
    result = {}
    for m in memberships:
        if m.deactivated_at is not None:
            result[m.pk] = DEACTIVATED
        elif m.pk not in played and sum(1 for start in starts if start >= m.created) >= 2:
            seen = [t for t in (m.last_seen, latest.get(m.pk)) if t is not None]
            staff = m.is_game_master or m.is_club_admin
            seen_lately = cutoff is not None and seen and max(seen) >= cutoff
            result[m.pk] = ACTIVE if staff and seen_lately else INACTIVE
        elif not hide_new and _would_be_new(m.pk, m.created, played, now):
            result[m.pk] = NEW
        elif cutoff is None or m.created > cutoff:
            result[m.pk] = ACTIVE
        else:
            seen = [t for t in (m.last_seen, latest.get(m.pk)) if t is not None]
            result[m.pk] = ACTIVE if seen and max(seen) >= cutoff else INACTIVE
    return result


def mark(club, members):
    """Set ``.status`` on each membership and return them active, new, inactive (stable)."""
    members = list(members)
    status = statuses(club, members)
    for m in members:
        m.status = status[m.pk]
    members.sort(key=lambda m: ORDER[m.status])
    return members


def club_statuses(club):
    """Return {membership id: status} for the whole club."""
    from accounts.models import Membership

    return statuses(club, list(Membership.objects.for_club(club)))


def rank_queryset(queryset, status, member_field="pk"):
    """Order a queryset active, new, inactive by its member, keeping its own order within each."""
    order = list(queryset.query.order_by)
    whens = [
        When(**{f"{member_field}__in": ids}, then=Value(ORDER[name]))
        for name in (NEW, INACTIVE, DEACTIVATED)
        if (ids := [pk for pk, value in status.items() if value == name])
    ]
    if not whens:
        return queryset
    rank = Case(*whens, default=Value(0), output_field=IntegerField())
    return queryset.order_by(rank, *order)


def label(name, status):
    """Plain-text form of the badge, for select options."""
    if status == NEW:
        return f"{name} (new)"
    if status == INACTIVE:
        return f"{name} (inactive)"
    return name
