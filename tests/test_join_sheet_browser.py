"""Browser tests: the join sheet prints on one Letter page and fits a phone.

Run with: pytest -m browser tests/test_join_sheet_browser.py
"""

import re
import zlib
from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone
from playwright.sync_api import sync_playwright

from accounts import invites
from accounts.models import ClubPosterSettings
from downtime.models import DowntimeAction, DowntimeEntry
from play_sessions.models import PlaySession
from quests.models import Quest
from shops.models import Shop
from tests.browser import open_page, session_cookie

pytestmark = [
    pytest.mark.browser,
    pytest.mark.story("U2474"),
    pytest.mark.django_db(transaction=True),
]

ALL_NUMBERS = [
    "players",
    "characters",
    "dead_characters",
    "items",
    "sessions",
    "quests",
    "shops",
    "top_level",
]


@pytest.fixture
def sheet(club, club_admin):
    action = DowntimeAction.objects.create(club=club, name="Fish")
    DowntimeEntry.objects.create(action=action, label="Found a coin")
    Quest.objects.create(club=club, name="Rats")
    Shop.objects.create(club=club, name="Emporium")
    ClubPosterSettings.objects.create(
        club=club, tagline="Play Dungeons & Dragons with us.", stats=ALL_NUMBERS
    )
    PlaySession.objects.create(
        club=club,
        title="Game",
        starts_at=timezone.now() + timedelta(days=3),
        ends_at=timezone.now() + timedelta(days=3, hours=3),
        location="The Rusty Flagon Inn",
    )
    link = invites.create_link(club, created_by=club_admin, label="Flyer")
    return {
        "path": reverse("invites:link_poster", args=[club.slug, link.pk]),
        "cookie": session_cookie(club_admin),
    }


def _print_scale(pdf):
    """Return the page scale of page 1: 3.125 means no shrink (see the wiki)."""
    for chunk in re.findall(rb"stream\r?\n(.*?)endstream", pdf, re.S):
        try:
            data = zlib.decompress(chunk)
        except zlib.error:
            continue
        m = re.search(rb"\.24 0 0 -\.24[^\n]*\n[^\n]*?([\d.]+) 0 0 [\d.]+ [\d.-]+ [\d.-]+ cm", data)
        if m:
            return float(m.group(1))
    return None


def _check_print(page):
    page.emulate_media(media="print")
    pdf = page.pdf(format="Letter", prefer_css_page_size=True, print_background=True)
    assert len(re.findall(rb"/Type\s*/Page\b", pdf)) == 1
    scale = _print_scale(pdf)
    assert scale is None or scale == pytest.approx(3.125, abs=0.01)
    qr = page.locator(".wm-poster img").first
    assert qr.bounding_box()["width"] >= 2.8 * 96
    return pdf


def test_prints_on_one_letter_page(sheet, live_server):
    with sync_playwright() as pw:
        browser, page = open_page(pw, live_server, sheet["cookie"], sheet["path"])
        _check_print(page)
        browser.close()


def test_long_club_name_prints_on_one_letter_page(sheet, club, live_server):
    club.name = "W" * 200
    club.save()
    with sync_playwright() as pw:
        browser, page = open_page(pw, live_server, sheet["cookie"], sheet["path"])
        _check_print(page)
        browser.close()


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_no_sideways_scroll_at_375(sheet, live_server, scheme):
    with sync_playwright() as pw:
        browser, page = open_page(
            pw,
            live_server,
            sheet["cookie"],
            sheet["path"],
            width=375,
            height=800,
            color_scheme=scheme,
        )
        assert page.evaluate(
            "() => document.documentElement.scrollWidth <= document.documentElement.clientWidth"
        )
        browser.close()


@pytest.fixture
def typical_sheet(club, club_admin):
    club.name = "Vassalboro Public Library"
    club.save()
    action = DowntimeAction.objects.create(club=club, name="Winter Errands")
    DowntimeEntry.objects.create(action=action, label="Found a coin")
    Quest.objects.create(club=club, name="Soup for the Snowbound")
    Shop.objects.create(club=club, name="General Store")
    ClubPosterSettings.objects.create(
        club=club, tagline="Play Dungeons & Dragons with us. New players welcome.", stats=[]
    )
    PlaySession.objects.create(
        club=club,
        title="Game",
        starts_at=timezone.now() + timedelta(days=3),
        ends_at=timezone.now() + timedelta(days=3, hours=3),
        location="Vassalboro Public Library",
    )
    link = invites.create_link(club, created_by=club_admin, label="Flyer")
    return {
        "path": reverse("invites:link_poster", args=[club.slug, link.pk]),
        "cookie": session_cookie(club_admin),
    }


_TOPS = """(sels) => sels.map(s => {
  const e = document.querySelector(s);
  return e ? e.getBoundingClientRect().top : null;
})"""

_BLACK = """() => [...document.querySelectorAll('.wm-poster, .wm-poster *')].flatMap(e => {
  const c = getComputedStyle(e);
  return [c.color, c.borderTopColor, c.borderBottomColor];
}).filter(v => v !== 'rgb(0, 0, 0)')"""


@pytest.mark.story("U2475")
def test_typical_sheet_fills_the_page_in_order_and_black(typical_sheet, live_server):
    with sync_playwright() as pw:
        browser, page = open_page(
            pw, live_server, typical_sheet["cookie"], typical_sheet["path"], width=720, height=960
        )
        _check_print(page)
        box = page.evaluate(
            """() => {
              const p = document.querySelector('.wm-poster').getBoundingClientRect();
              const u = document.querySelector('.wm-poster-url').getBoundingClientRect();
              const q = document.querySelector('.wm-poster img').getBoundingClientRect();
              const s = document.querySelector('.wm-poster-steps').getBoundingClientRect();
              return {
                used: u.bottom - p.top,
                qrTop: q.top, qrBottom: q.bottom, stepsTop: s.top, stepsBottom: s.bottom,
                cols: getComputedStyle(document.querySelector('.wm-poster-cells'))
                  .gridTemplateColumns.split(' ').length,
              };
            }"""
        )
        assert 0.85 * 960 <= box["used"] <= 960
        assert box["qrTop"] < box["stepsBottom"] and box["stepsTop"] < box["qrBottom"]
        assert box["cols"] == 2
        tops = page.evaluate(
            _TOPS,
            [
                ".wm-poster-title",
                ".wm-poster-tagline",
                ".wm-poster-join",
                ".wm-poster-cells",
                ".wm-poster-next",
                ".wm-poster-url",
            ],
        )
        assert None not in tops
        assert tops == sorted(tops)
        assert page.evaluate(_BLACK) == []
        browser.close()


@pytest.mark.story("U2475")
def test_every_number_and_long_name_together_print_on_one_page(sheet, club, live_server):
    club.name = "W" * 200
    club.save()
    with sync_playwright() as pw:
        browser, page = open_page(pw, live_server, sheet["cookie"], sheet["path"])
        _check_print(page)
        browser.close()
