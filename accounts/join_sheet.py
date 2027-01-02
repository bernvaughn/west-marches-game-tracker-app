"""What the "Join us" sheet says: saved choices, live examples and the next game."""

from dataclasses import dataclass, field
from datetime import date

from django.db.models import Count

from downtime.models import DowntimeAction
from play_sessions.core import club_day
from play_sessions.models import PlaySession
from play_sessions.timefmt import to_club_local
from quests.models import Quest
from shops.buildings import Building
from shops.models import Shop

from .features import feature_enabled
from .models import ClubPosterSettings
from .plan_limits import plan_allows

SLOTS = ("downtime", "quests", "shops")
AUTO = "auto"
HIDE = "hide"

_CELLS = (
    (
        "downtime",
        "Go on small adventures",
        "Choose what your hero does and see what they find.",
        "Now on:",
    ),
    ("quests", "Finish quests", "Bring what the town needs and get a reward.", "Now on:"),
    ("shops", "Shop in town", "Spend your gold on gear and potions.", "First stop:"),
)


@dataclass(frozen=True)
class Cell:
    key: str
    heading: str
    text: str
    lead: str = ""
    example: str = ""
    ends_before_game: date | None = None


@dataclass(frozen=True)
class NextGame:
    starts_at: object
    when: str
    place: str


@dataclass(frozen=True)
class Sheet:
    tagline: str
    steps: tuple
    cells: tuple = field(default_factory=tuple)
    next_game: NextGame | None = None
    link_expires_first: bool = False


def _pick_order(rows):
    """Not starter first, then rows with an end date (soonest first), then name."""
    return sorted(
        rows, key=lambda r: (r.is_starter, r.end_date is None, r.end_date or date.max, r.name)
    )


def live_examples(club, slot, today):
    """List all choices live today, including those that end before the game."""
    return [(r.pk, r.name) for r in _live_rows(club, slot, today)]


def _live_rows(club, slot, today):
    if slot == "downtime":
        adventures_ok = plan_allows(club, "adventures")
        rows = [
            a
            for a in DowntimeAction.objects.for_club(club).live_on(today).with_play_flags()
            if (a.has_root_prompt and adventures_ok)
            or (a.has_plain_entry and not a.has_root_prompt)
        ]
        rows = _pick_order(rows)
    elif slot == "quests":
        quests = Quest.objects.for_club(club).live_on(today).annotate(done=Count("completions"))
        rows = _pick_order(
            [q for q in quests if q.max_completions is None or q.done < q.max_completions]
        )
    elif slot == "shops":
        shops = Shop.objects.for_club(club)
        rows = sorted(
            shops,
            key=lambda s: (s.building != Building.GENERAL_STORE, s.street_position, s.name),
        )
    else:
        return []
    return rows


def _pick_example(rows, pick, game_day):
    """Keep a live admin choice, otherwise use the first example open through game day."""
    fallback = None
    for row in rows:
        end = getattr(row, "end_date", None)  # Shops have no end date.
        ends_early = game_day and end and end < game_day
        if row.pk == pick:
            return row.name, end if ends_early else None
        if not ends_early and fallback is None:
            fallback = row.name
            if pick == AUTO:
                break
    return fallback, None


def _saved(club):
    row = ClubPosterSettings.objects.filter(club=club).first()
    return row


def _clean_value(value):
    if value in (AUTO, HIDE):
        return value
    if isinstance(value, int) and not isinstance(value, bool) and value > 0:
        return value
    return None


def choice(club, slot):
    """The saved "auto", "hide" or row id for a slot."""
    row = _saved(club)
    examples = row.examples if row and isinstance(row.examples, dict) else {}
    value = _clean_value(examples.get(slot, AUTO))
    return AUTO if value is None else value


def save_choices(club, *, tagline, examples):
    """Clean and store the tagline and example choices. Never touches stats."""
    tagline = " ".join((tagline or "").split())[:120]
    clean = {}
    for slot in SLOTS:
        value = _clean_value((examples or {}).get(slot))
        if value is not None:
            clean[slot] = value
    ClubPosterSettings.objects.update_or_create(
        club=club,
        defaults={"tagline": tagline, "examples": clean},
        create_defaults={"tagline": tagline, "examples": clean, "stats": []},
    )


def game_time_text(club, starts_at, ends_at):
    """Club-local text such as "Sunday, January 10, 1 to 4 PM"."""
    start = to_club_local(club, starts_at)
    day = f"{start:%A, %B} {start.day}"

    def clock(dt, with_ampm):
        text = f"{dt.hour % 12 or 12}"
        if dt.minute:
            text += f":{dt.minute:02d}"
        return text + (f" {dt:%p}" if with_ampm else "")

    if ends_at is None:
        return f"{day}, {clock(start, True)}"
    end = to_club_local(club, ends_at)
    if end.date() != start.date() or end <= start:
        return f"{day}, {clock(start, True)}"
    if start.strftime("%p") == end.strftime("%p"):
        return f"{day}, {clock(start, False)} to {clock(end, True)}"
    return f"{day}, {clock(start, True)} to {clock(end, True)}"


def _next_game(club, now):
    if not feature_enabled(club, "sessions"):
        return None
    session = (
        PlaySession.objects.for_club(club)
        .filter(cancelled=False, starts_at__gt=now)
        .order_by("starts_at")
        .first()
    )
    if session is None:
        return None
    return NextGame(
        starts_at=session.starts_at,
        when=game_time_text(club, session.starts_at, session.ends_at),
        place=(session.location or "").strip(),
    )


def build(club, link, now):
    """Build the sheet for a club and an invite link."""
    row = _saved(club)
    third = (
        "Make your character"
        if link.auto_approve
        else "Make your character when a club admin lets you in"
    )
    steps = ("Make an account", "Open the email we send you", third)
    today = club_day(club, now)
    game = _next_game(club, now)
    game_day = club_day(club, game.starts_at) if game else None
    cells = []
    for key, heading, text, lead in _CELLS:
        if not feature_enabled(club, key):
            continue
        pick = choice(club, key)
        if pick == HIDE:
            continue
        rows = _live_rows(club, key, today)
        example, early_end = _pick_example(rows, pick, game_day)
        if example:
            cells.append(Cell(key, heading, text, lead, example, early_end))
    cells.append(
        Cell(
            "grow",
            "Grow your character",
            "Level up, collect treasure and keep it all on your phone.",
        )
    )
    return Sheet(
        tagline=row.tagline if row else "",
        steps=steps,
        cells=tuple(cells),
        next_game=game,
        link_expires_first=bool(game and link.expires_at and link.expires_at < game.starts_at),
    )
