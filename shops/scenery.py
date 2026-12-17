"""The Town sky: a pure function of the club's local time (stories U547, U548)."""

from dataclasses import dataclass
from datetime import datetime, time, timedelta

from accounts.features import feature_enabled
from play_sessions.core import from_club_local, to_club_local
from play_sessions.models import PlaySession

SEASON_NAMES = {"winter": "Winter", "spring": "Spring", "summer": "Summer", "autumn": "Autumn"}


def phase_for(hour):
    """Dawn 5-7, day 7-18, dusk 18-20, night otherwise (local hour)."""
    if 5 <= hour < 7:
        return "dawn"
    if 7 <= hour < 18:
        return "day"
    if 18 <= hour < 20:
        return "dusk"
    return "night"


def season_for(month):
    """Meteorological seasons: Dec-Feb winter, Mar-May spring, Jun-Aug summer, Sep-Nov autumn."""
    if month in (12, 1, 2):
        return "winter"
    if 3 <= month <= 5:
        return "spring"
    if 6 <= month <= 8:
        return "summer"
    return "autumn"


def session_today(club, local_date):
    """True when the club has an active session on this club-local date."""
    if not feature_enabled(club, "sessions"):
        return False
    start = from_club_local(club, datetime.combine(local_date, time.min))
    end = from_club_local(club, datetime.combine(local_date + timedelta(days=1), time.min))
    return (
        PlaySession.objects.for_club(club)
        .filter(cancelled=False, starts_at__gte=start, starts_at__lt=end)
        .exists()
    )


@dataclass(frozen=True)
class TownScene:
    phase: str
    season: str
    bunting: bool

    @property
    def css_classes(self):
        classes = f"wm-town-scene--{self.phase} wm-town-scene--{self.season}"
        if self.bunting:
            classes += " wm-town-scene--bunting"
        return classes

    @property
    def label(self):
        return f"{SEASON_NAMES[self.season]} {self.phase}"


def town_scene(club, now):
    """Return the scene for ``club`` at the aware datetime ``now``."""
    local = to_club_local(club, now)
    return TownScene(
        phase=phase_for(local.hour),
        season=season_for(local.month),
        bunting=session_today(club, local.date()),
    )
