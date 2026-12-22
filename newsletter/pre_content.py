"""Pre-issue content builder: session details, RSVPs, new quests, closing shops.

The document only ever carries public fields. ``gm_notes`` and other GM-only
fields are never read here.
"""

from django.utils import timezone
from django.utils.formats import date_format

from accounts.features import feature_enabled
from accounts.models import Membership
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


def _session_details_section(club, session):
    """Build the Session details section from public session fields only."""
    starts_local = to_club_local(club, session.starts_at)
    detail = f"From {format_session_time(session.starts_at, club)}"
    if session.ends_at is not None:
        detail += f" to {format_session_time(session.ends_at, club)}"
    items = [
        item("date", date_format(starts_local.date(), "DATE_FORMAT"), detail),
        item("place", "Place", session.location),
        item("notes", "Notes", session.notes),
    ]
    return section("session", "Session details", items)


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
    members = Membership.objects.for_club(club).current().select_related("user")
    for member in members:
        name = str(member.user)
        answer = answers.get(member.pk)
        if answer is None:
            not_answered.append((name, member.pk))
        else:
            groups[answer].append((name, member.pk))

    sections = []
    for answer, label in RSVP_GROUPS:
        entries = sorted(groups[answer])
        items = [item(f"rsvp:{pk}", name) for name, pk in entries]
        sections.append(section(f"rsvp-{answer}", f"RSVPs: {label}", items))
    entries = sorted(not_answered)
    items = [item(f"rsvp:{pk}", name) for name, pk in entries]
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
    """Return the unfiltered quest and shop suggestions for the editor controls."""
    club = issue.session.club
    session = issue.session
    data = {"quests": [], "shops": []}
    if feature_enabled(club, "quests"):
        data["quests"] = _quest_items(club, session)
    if feature_enabled(club, "shops"):
        data["shops"] = _shop_items(club, session)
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
    if feature_enabled(club, "shops"):
        doc["sections"].append(section("shops", "Closing shops", _shop_items(club, session)))
    return apply_selection(doc, issue.selection or {})
