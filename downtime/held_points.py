"""Preview and settle a club's held downtime points."""

from dataclasses import dataclass, field

from django.db import transaction
from django.utils import timezone
from django.utils.formats import date_format

from accounts.features import feature_enabled, set_feature
from play_sessions import core, rsvp_awards
from play_sessions.awards import _apply_award_delta
from play_sessions.models import SessionAward, SessionRsvpAward
from player_characters.models import Character
from quests.models import QuestCompletion
from quests.services import pay_quest_points

from .models import ClearedHeldPoints
from .services import InsufficientPoints, balance

Line = ClearedHeldPoints.Line
CHOOSABLE = ("past_rsvp", "attendance", "quests")


@dataclass
class HeldItem:
    line: str
    character: Character
    points: int
    reason: str
    source: str
    row: SessionRsvpAward | SessionAward | QuestCompletion
    short: bool = False


@dataclass
class HeldLine:
    key: str
    label: str
    items: list[HeldItem] = field(default_factory=list)

    @property
    def total(self):
        return sum(item.points for item in self.items)

    @property
    def taken_back(self):
        return sum(item.points for item in self.items if item.points < 0)

    @property
    def character_count(self):
        return len({item.character.pk for item in self.items})

    @property
    def details_label(self):
        if self.label.startswith("RSVP"):
            return self.label
        return self.label[:1].lower() + self.label[1:]

    @property
    def total_text(self):
        count = self.character_count
        people = f"{count} character{'' if count == 1 else 's'}"
        total = self.total
        if total < 0:
            points = -total
            return f"takes back {points} point{'' if points == 1 else 's'} from {people}"
        return f"{total} point{'' if total == 1 else 's'} for {people}"

    @property
    def short_items(self):
        return [item for item in self.items if item.short]


@dataclass
class Settlement:
    paid: dict[str, HeldLine] = field(default_factory=dict)
    cleared: dict[str, HeldLine] = field(default_factory=dict)
    failed: list[HeldItem] = field(default_factory=list)


def _session_item(club, row, now):
    session = row.session
    points = row.held_points - row.points
    if isinstance(row, SessionRsvpAward):
        upcoming = session.starts_at > now and not session.cancelled
        line = Line.UPCOMING_RSVP if upcoming else Line.PAST_RSVP
        action = "RSVP for"
        source = f"play_session_rsvp:{session.pk}"
    else:
        line = Line.ATTENDANCE
        action = "Attended" if points > 0 else "Correction for"
        source = f"play_session:{session.pk}"

    local_date = core.to_club_local(club, session.starts_at).date()
    reason = f"{action} {session.title} on {date_format(local_date, 'DATE_FORMAT')}"
    return HeldItem(line, row.character, points, reason, source, row)


def _held_items(club, now, *, lock):
    def rows(query):
        if lock:
            query = query.select_for_update(of=("self",))
        return query.order_by("pk")

    for model in (SessionRsvpAward, SessionAward):
        awards = (
            model.objects.for_club(club)
            .filter(held_points__isnull=False)
            .select_related("session__club", "character")
        )
        for row in rows(awards):
            if row.held_points == row.points:
                # Attendance can return to the paid target while downtime is off.
                if lock:
                    row.held_points = None
                    row.save(update_fields=["held_points"])
                continue
            yield _session_item(club, row, now)

    quests = (
        QuestCompletion.objects.for_club(club)
        .filter(held_downtime_points__gt=0)
        .select_related("quest__club", "character")
    )
    for row in rows(quests):
        yield HeldItem(
            Line.QUESTS,
            row.character,
            row.held_downtime_points,
            f"Reward for quest {row.quest.name}",
            f"quest:{row.pk}",
            row,
        )


def _add(lines, item):
    if item.line not in lines:
        lines[item.line] = HeldLine(item.line, item.line.label)
    lines[item.line].items.append(item)


def held_summary(club, now=None) -> dict[str, HeldLine]:
    """Preview holds even while downtime is off."""
    lines = {}
    running = {}
    for item in _held_items(club, now or timezone.now(), lock=False):
        pk = item.character.pk
        if pk not in running:
            running[pk] = balance(item.character)
        if item.points < 0 and running[pk] + item.points < 0:
            item.short = True
        else:
            running[pk] += item.points
        _add(lines, item)
    return {key: lines[key] for key in Line.values if key in lines}


def _release(row):
    if isinstance(row, QuestCompletion):
        row.held_downtime_points = 0
        row.save(update_fields=["held_downtime_points"])
    else:
        row.held_points = None
        row.save(update_fields=["held_points"])


def _pay(club, item, by):
    row = item.row
    if isinstance(row, SessionRsvpAward):
        rsvp_awards._write_award(club, row, item.points)
    elif isinstance(row, SessionAward):
        _apply_award_delta(row.session, item.character, item.points, row, by)
        _release(row)
    else:
        pay_quest_points(row, item.points, by)
        _release(row)


def _settle_locked(club, by, pay, now):
    result = Settlement()
    if not feature_enabled(club, "downtime"):
        return result

    selected = {Line.UPCOMING_RSVP, *pay}
    for item in _held_items(club, now or timezone.now(), lock=True):
        if item.line in selected:
            try:
                _pay(club, item, by)
            except InsufficientPoints:
                result.failed.append(item)
            else:
                _add(result.paid, item)
        else:
            ClearedHeldPoints.objects.create(
                club=club,
                character=item.character,
                character_name=item.character.name,
                line=item.line,
                points=item.points,
                reason=item.reason,
                source=item.source,
                cleared_by=by,
            )
            _release(item.row)
            _add(result.cleared, item)
    return result


@transaction.atomic
def settle_held_points(club, by, pay, now=None) -> Settlement:
    """Re-read holds under lock so two admins cannot settle the same item."""
    return _settle_locked(rsvp_awards._lock_club(club.pk), by, pay, now)


def pay_all_held_points(club, by=None):
    return settle_held_points(club, by, pay=CHOOSABLE)


@transaction.atomic
def turn_downtime_on(club, by=None, pay=CHOOSABLE) -> Settlement | None:
    """Settle only on the first switch, even with a stale club instance."""
    locked = rsvp_awards._lock_club(club.pk)
    changed = set_feature(locked, "downtime", True)
    result = _settle_locked(locked, by, pay, None) if changed else None
    club.disabled_features = locked.disabled_features
    return result
