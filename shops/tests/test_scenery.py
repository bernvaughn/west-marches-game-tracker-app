import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.features import set_feature
from play_sessions.models import PlaySession
from shops.scenery import season_for, town_scene

pytestmark = pytest.mark.django_db

CSS = Path(__file__).resolve().parents[2] / "static/css/areas/town_scene.css"


def utc_for(zone, y, mo, d, h, mi=0):
    return datetime(y, mo, d, h, mi, tzinfo=ZoneInfo(zone)).astimezone(UTC)


def make_session(club, when, **kw):
    return PlaySession.objects.create(club=club, title="Delve", starts_at=when, **kw)


@pytest.mark.story("U547")
@pytest.mark.parametrize("zone", ["Europe/London", "America/Los_Angeles"])
@pytest.mark.parametrize(
    "hour,minute,phase",
    [
        (4, 59, "night"),
        (5, 0, "dawn"),
        (6, 59, "dawn"),
        (7, 0, "day"),
        (17, 59, "day"),
        (18, 0, "dusk"),
        (19, 59, "dusk"),
        (20, 0, "night"),
    ],
)
def test_phase_boundaries(club, zone, hour, minute, phase):
    club.timezone = zone
    assert town_scene(club, utc_for(zone, 2026, 3, 10, hour, minute)).phase == phase


@pytest.mark.story("U547")
def test_same_instant_differs_by_zone(club, other_club):
    club.timezone = "Europe/London"
    other_club.timezone = "America/Los_Angeles"
    now = datetime(2026, 7, 1, 12, 0, tzinfo=UTC)
    assert town_scene(club, now).phase == "day"
    assert town_scene(other_club, now).phase == "dawn"


@pytest.mark.story("U547")
@pytest.mark.parametrize(
    "month,season",
    [(12, "winter"), (1, "winter"), (2, "winter"), (3, "spring"), (4, "spring"), (5, "spring")]
    + [(6, "summer"), (7, "summer"), (8, "summer"), (9, "autumn"), (10, "autumn"), (11, "autumn")],
)
def test_seasons_by_month(month, season):
    assert season_for(month) == season


@pytest.mark.story("U548")
def test_bunting_rules(club, other_club):
    club.timezone = "Pacific/Auckland"
    club.save()
    now = utc_for("Pacific/Auckland", 2026, 5, 10, 12)
    assert not town_scene(club, now).bunting
    make_session(club, utc_for("Pacific/Auckland", 2026, 5, 10, 23, 30))
    assert town_scene(club, now).bunting
    assert not town_scene(club, now + timedelta(days=1)).bunting
    assert not town_scene(club, now - timedelta(days=1)).bunting
    assert not town_scene(other_club, now).bunting


@pytest.mark.story("U548")
def test_bunting_late_evening_when_utc_is_tomorrow(club):
    club.timezone = "America/Los_Angeles"
    club.save()
    make_session(club, utc_for("America/Los_Angeles", 2026, 5, 10, 23, 30))
    assert town_scene(club, utc_for("America/Los_Angeles", 2026, 5, 10, 9)).bunting
    assert not town_scene(club, utc_for("America/Los_Angeles", 2026, 5, 11, 9)).bunting


@pytest.mark.story("U548")
def test_bunting_ignores_cancelled_and_feature_off(club):
    now = datetime(2026, 5, 10, 12, 0, tzinfo=UTC)
    club.timezone = "UTC"
    club.save()
    session = make_session(club, now, cancelled=True)
    assert not town_scene(club, now).bunting
    session.cancelled = False
    session.save()
    assert town_scene(club, now).bunting
    set_feature(club, "sessions", False)
    assert not town_scene(club, now).bunting


def index(client, club):
    return client.get(reverse("shops:index", args=[club.slug])).content.decode()


@pytest.mark.story("U547")
@pytest.mark.story("U548")
def test_page_classes_and_bunting(login, player, club, shop, always_open):
    c = login(player)
    scene = town_scene(club, timezone.now())
    body = index(c, club)
    assert "wm-town-scene" in body
    assert f"wm-town-scene--{scene.phase}" in body
    assert f"wm-town-scene--{scene.season}" in body
    assert "wm-town-scene__bunting" not in body
    assert "Session day" not in body
    make_session(club, timezone.now())
    body = index(c, club)
    assert "wm-town-scene__bunting" in body
    assert "Session day: the bunting is up." in body


@pytest.mark.story("U547")
def test_club_goals_button_follows_feature(login, player, club, shop, always_open):
    c = login(player)
    link = reverse("goals:index", args=[club.slug])
    set_feature(club, "goals", True)
    body = index(c, club)
    assert "Club goals" in body
    assert f'href="{link}"' in body
    set_feature(club, "goals", False)
    assert "Club goals" not in index(c, club)


def strip_blocks(css, prefix):
    out, i = "", 0
    while True:
        j = css.find(prefix, i)
        if j < 0:
            return out + css[i:]
        out += css[i:j]
        depth, k = 0, css.index("{", j)
        while True:
            depth += {"{": 1, "}": -1}.get(css[k], 0)
            k += 1
            if depth == 0:
                break
        i = k


@pytest.mark.story("U547")
def test_motion_only_when_reduced_motion_allows():
    css = CSS.read_text()
    rest = strip_blocks(css, "@media (prefers-reduced-motion: no-preference)")
    assert not re.search(r"animation|transition", rest)
    assert "@media print" in css
    printed = css[css.index("@media print") :]
    assert ".wm-town-scene__sky" in printed and "display: none" in printed
