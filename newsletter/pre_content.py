"""Pre-issue content builder: session details, RSVPs, new quests and downtime, shops, endings.

The document only ever carries public fields. ``gm_notes`` and other GM-only
fields are never read here.
"""

from datetime import timedelta

from django.utils import timezone
from django.utils.formats import date_format

from accounts.features import feature_enabled
from accounts.models import Membership
from downtime.models import DowntimeAction
from play_sessions.models import PlayerRSVP, PlaySession
from play_sessions.timefmt import format_session_time
from quests.models import Quest
from shops.models import Rotation

from .core import to_club_local
from .document import apply_selection, empty_document, item, section

RSVP_GROUPS = (
    (PlayerRSVP.Answer.YES, "Yes"),
    (PlayerRSVP.Answer.MAYBE, "Maybe"),
    (PlayerRSVP.Answer.NO, "No"),
)

ENDING_FALLBACK_DAYS = 28


def _session_day(club, session):
    """Return the session's start day in club-local time."""
    return to_club_local(club, session.starts_at).date()


def _previous_session(club, session):
    """Return the latest non-cancelled club session that starts earlier."""
    return (
        PlaySession.objects.for_club(club)
        .filter(starts_at__lt=session.starts_at, cancelled=False)
        .order_by("-starts_at")
        .first()
    )


def _next_session(club, session):
    """Return the earliest non-cancelled club session that starts later."""
    return (
        PlaySession.objects.for_club(club)
        .filter(starts_at__gt=session.starts_at, cancelled=False)
        .order_by("starts_at")
        .first()
    )


def _session_details_section(club, session):
    """Build the Session details section from public session fields only."""
    starts_local = to_club_local(club, session.starts_at)
    detail = f"From {format_session_time(session.starts_at, club)}"
    if session.ends_at is not None:
        detail += f" to {format_session_time(session.ends_at, club)}"
    items = [item("date", date_format(starts_local.date(), "DATE_FORMAT"), detail)]
    if session.location:
        items.append(item("place", "Place", session.location))
    if session.notes:
        items.append(item("notes", "Notes", session.notes))
    return section("session", "Session details", items)


def _more_item(key, count):
    """One last item for members with no display name; never a name or an address."""
    if not count:
        return []
    return [item(key, f"{count} more member{'s' if count != 1 else ''}")]


def _rsvp_sections(club, session):
    """Build one RSVP section per answer group, plus not answered.

    Every club membership is listed; answers are read per membership. Each
    group is sorted by the member's display name.
    """
    answers = {
        rsvp.member_id: rsvp.answer
        for rsvp in PlayerRSVP.objects.filter(session=session).only("member_id", "answer")
    }
    groups = {answer: [] for answer, _label in RSVP_GROUPS}
    not_answered = []
    nameless = {answer: 0 for answer, _label in RSVP_GROUPS}
    nameless_none = 0
    members = Membership.objects.for_club(club).current().select_related("user")
    for member in members:
        name = (member.user.display_name or "").strip()
        answer = answers.get(member.pk)
        if not name:
            if answer is None:
                nameless_none += 1
            else:
                nameless[answer] += 1
        elif answer is None:
            not_answered.append((name, member.pk))
        else:
            groups[answer].append((name, member.pk))

    sections = []
    for answer, label in RSVP_GROUPS:
        entries = sorted(groups[answer])
        items = [item(f"rsvp:{pk}", name) for name, pk in entries]
        items += _more_item("rsvp-more:" + answer, nameless[answer])
        sections.append(section(f"rsvp-{answer}", f"RSVPs: {label}", items))
    entries = sorted(not_answered)
    items = [item(f"rsvp:{pk}", name) for name, pk in entries]
    items += _more_item("rsvp-more:none", nameless_none)
    sections.append(section("rsvp-none", "RSVPs: Not answered", items))
    return sections


def _quest_items(club, session):
    """Return new-quest suggestion items for the issue's session.

    A quest qualifies when its start date is after the previous non-cancelled
    session's club-local day (exclusive) and on or before this session's day
    (inclusive). With no previous session only the upper bound applies.
    Undated quests are skipped.
    """
    session_day = _session_day(club, session)
    quests = Quest.objects.for_club(club).filter(
        start_date__isnull=False, start_date__lte=session_day, held_by_goal=False
    )
    previous = _previous_session(club, session)
    if previous is not None:
        previous_day = to_club_local(club, previous.starts_at).date()
        quests = quests.filter(start_date__gt=previous_day)
    quests = quests.order_by("start_date", "name")
    items = []
    for quest in quests:
        detail = f"Starts {date_format(quest.start_date, 'DATE_FORMAT')}"
        if quest.description:
            detail += f": {quest.description}"
        items.append(item(f"quest:{quest.pk}", quest.name, detail))
    return items


def _downtime_items(club, session):
    """Return new downtime-action items, with the same window as new quests."""
    session_day = _session_day(club, session)
    actions = DowntimeAction.objects.for_club(club).filter(
        start_date__isnull=False, start_date__lte=session_day, held_by_goal=False
    )
    previous = _previous_session(club, session)
    if previous is not None:
        previous_day = to_club_local(club, previous.starts_at).date()
        actions = actions.filter(start_date__gt=previous_day)
    items = []
    for action in actions.order_by("start_date", "name"):
        detail = f"Starts {date_format(action.start_date, 'DATE_FORMAT')}"
        if action.description:
            detail += f": {action.description}"
        items.append(item(f"downtime:{action.pk}", action.name, detail))
    return items


def _ending_items(club, session, *, downtime, quests):
    """Return items for downtime actions and quests that end before the next session.

    The window runs from the session day (inclusive) to the next session's
    club-local day (exclusive). With no later session it ends 28 days after
    the session day. Rows held by a goal are skipped.
    """
    first = _session_day(club, session)
    following = _next_session(club, session)
    if following is not None:
        last_exclusive = to_club_local(club, following.starts_at).date()
    else:
        last_exclusive = first + timedelta(days=ENDING_FALLBACK_DAYS)
    models = []
    if downtime:
        models.append(("downtime", "Downtime action", DowntimeAction))
    if quests:
        models.append(("quest", "Quest", Quest))
    rows = []
    for kind, label, model in models:
        found = model.objects.for_club(club).filter(
            end_date__gte=first, end_date__lt=last_exclusive, held_by_goal=False
        )
        rows.extend((obj.end_date, obj.name.lower(), kind, label, obj) for obj in found)
    rows.sort(key=lambda row: row[:3])
    return [
        item(
            f"ending:{kind}:{obj.pk}",
            obj.name,
            f"{label}, ends {date_format(end_date, 'DATE_FORMAT')}",
        )
        for end_date, _name, kind, label, obj in rows
    ]


def _shop_items(club, session):
    """Return closing-shop suggestion items for the issue's session.

    A rotation qualifies when its close date is after today and on or before
    the session's club-local day. A shop with no qualifying rotation, or one
    that does not belong to the club, is skipped. A shop in several qualifying
    rotations is listed once with its earliest close date.
    """
    today = to_club_local(club, timezone.now()).date()
    session_day = _session_day(club, session)
    if session_day < today:
        return []
    rotations = (
        Rotation.objects.for_club(club)
        .filter(close_date__gt=today, close_date__lte=session_day)
        .order_by("close_date")
        .prefetch_related("shops")
    )
    closes = {}
    for rotation in rotations:
        for shop in rotation.shops.all():
            if shop.club_id != club.pk:
                continue
            closes.setdefault(shop.pk, (shop, rotation.close_date))
    entries = sorted(closes.values(), key=lambda pair: (pair[1], pair[0].name.lower()))
    return [
        item(f"shop:{shop.pk}", shop.name, f"Closes {date_format(close_date, 'DATE_FORMAT')}")
        for shop, close_date in entries
    ]


def suggestions(issue):
    """Return the unfiltered suggestions for the editor controls."""
    club = issue.session.club
    session = issue.session
    data = {"quests": [], "downtime": [], "shops": [], "ending": []}
    quests_on = feature_enabled(club, "quests")
    downtime_on = feature_enabled(club, "downtime")
    if quests_on:
        data["quests"] = _quest_items(club, session)
    if downtime_on:
        data["downtime"] = _downtime_items(club, session)
    if feature_enabled(club, "shops"):
        data["shops"] = _shop_items(club, session)
    data["ending"] = _ending_items(club, session, downtime=downtime_on, quests=quests_on)
    return data


def build(issue):
    """Return the live pre document for the issue, with selection applied."""
    session = issue.session
    club = session.club
    doc = empty_document(issue, "pre")
    if session.ends_at is not None:
        doc["session"]["ends_at"] = to_club_local(club, session.ends_at).isoformat()

    doc["sections"].append(_session_details_section(club, session))
    doc["sections"].extend(_rsvp_sections(club, session))
    if feature_enabled(club, "quests"):
        doc["sections"].append(section("quests", "New quests", _quest_items(club, session)))
    downtime_on = feature_enabled(club, "downtime")
    quests_on = feature_enabled(club, "quests")
    if downtime_on:
        doc["sections"].append(
            section("downtime", "New downtime actions", _downtime_items(club, session))
        )
    if feature_enabled(club, "shops"):
        doc["sections"].append(section("shops", "Closing shops", _shop_items(club, session)))
    if downtime_on or quests_on:
        items = _ending_items(club, session, downtime=downtime_on, quests=quests_on)
        doc["sections"].append(section("ending", "Ending soon", items))
    return apply_selection(doc, issue.selection or {})
