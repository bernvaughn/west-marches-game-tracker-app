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
    pytest.mark.story("STORY_ID"),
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
