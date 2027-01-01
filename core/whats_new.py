"""One rule for what is New and what is Ending, shared by every surface."""

from dataclasses import dataclass
from datetime import date, datetime

from django.db.models import Count, Q
from django.urls import reverse
from django.utils.formats import date_format

ENDING_DAYS = 7


@dataclass(frozen=True)
class Badge:
    kind: str  # "new" or "ending"
    label: str


@dataclass(frozen=True)
class Entry:
    kind: str  # "shop", "quest" or "downtime"
    name: str
    line: str
    url: str
    opened: date | None
    ends: date | None


def local_day(club, moment):
    """Club-local date of a time. A date passes through; None gives None."""
    if moment is None:
        return None
    if isinstance(moment, datetime):
        from play_sessions.core import to_club_local

        return to_club_local(club, moment).date()
    return moment


def opened_on(obj, club):
    """The day a thing opened: its start date, else the club-local day it was created."""
    if obj.start_date:
        return obj.start_date
    return local_day(club, obj.created)


def _ending_label(ends, today):
    if ends is None:
        return None
    days = (ends - today).days
    if not 0 <= days <= ENDING_DAYS:
        return None
    if days == 0:
        return "Ends today"
    if days == 1:
        return "Ends tomorrow"
    return f"Ends in {days} days"


def _is_new(opened, since):
    return opened is not None and since is not None and opened > since


def since_day(membership, club):
    """Club-local day that New counts from: the last visit, else the join day. None: no member."""
    if membership is None:
        return None
    from accounts.activity import last_visit_before_today

    return local_day(club, last_visit_before_today(membership, club) or membership.created)


def badge(opened, ends, since, today, done=False):
    """The badge for one thing, or None. Ending wins over New. `since` is a club-local date.

    `done` is a thing the character finished and cannot repeat: it never shows New.
    """
    if isinstance(since, datetime):
        raise TypeError("since must be a club-local date; convert it with local_day()")
    label = _ending_label(ends, today)
    if label:
        return Badge("ending", label)
    if not done and _is_new(opened, since):
        return Badge("new", "New")
    return None


def shop_windows(club, today, shops):
    """`{shop_id: (opened, ends)}` for shops in an open rotation, in one query."""
    from shops.models import Rotation

    ids = [getattr(s, "pk", s) for s in shops]
    if not ids:
        return {}
    rows = (
        Rotation.objects.for_club(club)
        .filter(open_date__lte=today, shops__in=ids)
        .filter(Q(close_date__isnull=True) | Q(close_date__gte=today))
        .values_list("shops__id", "open_date", "close_date")
    )
    out = {}
    for shop_id, open_date, close_date in rows:
        if shop_id not in ids:
            continue
        if shop_id not in out:
            out[shop_id] = (open_date, close_date)
            continue
        opened, ends = out[shop_id]
        new_ends = None if ends is None or close_date is None else max(ends, close_date)
        out[shop_id] = (max(opened, open_date), new_ends)
    return out


def _line(label, ends):
    if ends is None:
        return label
    return f"{label}, ends {date_format(ends, 'DATE_FORMAT')}"


def collect(club, since, today):
    """New and ending things in the club: `{"new": [Entry], "ending": [Entry]}`."""
    from accounts.features import feature_enabled
    from downtime.models import DowntimeAction
    from quests.models import Quest
    from shops.services import open_shops
    from shops.town import KINDS, _quest_visible

    since_day = local_day(club, since)
    items = []  # (kind, name, url, opened, ends)

    if feature_enabled(club, KINDS["shop"].feature):
        shops = list(open_shops(club, today))
        windows = shop_windows(club, today, shops)
        for shop in shops:
            opened, ends = windows.get(shop.pk, (None, None))
            items.append(
                (
                    "shop",
                    shop.name,
                    reverse("shops:detail", kwargs={"club_slug": club.slug, "shop_id": shop.pk}),
                    opened,
                    ends,
                )
            )

    quests = Quest.objects.for_club(club).live_on(today).annotate(done=Count("completions"))
    for quest in quests:
        if _quest_visible(club, quest, today)[0]:
            items.append(
                (
                    "quest",
                    quest.name,
                    reverse("quests:detail", kwargs={"club_slug": club.slug, "pk": quest.pk}),
                    opened_on(quest, club),
                    quest.end_date,
                )
            )

    if feature_enabled(club, KINDS["downtime"].feature):
        for action in DowntimeAction.objects.for_club(club).live_on(today):
            items.append(
                (
                    "downtime",
                    action.name,
                    reverse("downtime:action", kwargs={"club_slug": club.slug, "pk": action.pk}),
                    opened_on(action, club),
                    action.end_date,
                )
            )

    labels = {"shop": "Shop", "quest": "Quest", "downtime": "Downtime action"}
    new, ending = [], []
    for kind, name, url, opened, ends in items:
        entry = Entry(kind, name, _line(labels[kind], ends), url, opened, ends)
        if _is_new(opened, since_day):
            new.append(entry)
        if _ending_label(ends, today):
            ending.append(entry)
    new.sort(key=lambda e: (-e.opened.toordinal(), e.name.casefold()))
    ending.sort(key=lambda e: (e.ends, e.name.casefold()))
    return {"new": new, "ending": ending}
