"""Check that the roster prints on one Chromium PDF page on Letter and A4 (``-m browser``)."""

import re

import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from play_sessions.models import PlaySession
from player_characters.models import Character

pytestmark = [pytest.mark.browser, pytest.mark.story("U1028")]

WIDTHS = {"Letter": 989, "A4": 1055}
HEADS = """() => [...document.querySelectorAll('.wm-roster thead th')].map(th => {
  const s = getComputedStyle(th);
  const r = document.createRange();
  r.selectNodeContents(th);
  const room = th.getBoundingClientRect().right - parseFloat(s.paddingRight);
  const spill = r.getBoundingClientRect().right > room + 0.5;
  return [th.textContent.trim(), s.color, s.backgroundColor, spill];
})"""


@pytest.mark.parametrize("paper", ["Letter", "A4"])
def test_roster_prints_on_one_page(live_server, club, game_master, paper):
    from playwright.sync_api import sync_playwright

    session = PlaySession.objects.create(club=club, title="Night", starts_at=timezone.now())
    owner = Membership.objects.get(user=game_master, club=club)
    chars = [Character.objects.create(club=club, owner=owner, name=f"Hero {i}") for i in range(8)]
    client = Client()
    client.force_login(game_master)
    url = live_server.url + reverse("play_tracker:roster", args=[club.slug, session.pk])
    url += "?" + "&".join(f"characters={c.pk}" for c in chars)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            page.context.add_cookies(
                [{"name": "sessionid", "value": client.cookies["sessionid"].value, "url": url}]
            )
            page.route("**/todo-badges/**", lambda route: route.abort())
            assert page.goto(url).status == 200
            page.wait_for_load_state("networkidle")
            page.emulate_media(media="print")
            page.evaluate("document.fonts.ready")
            assert page.locator(".wm-roster tbody tr").count() == 12
            # The sheet is laid out at the paper's printable width, not the window's.
            page.set_viewport_size({"width": WIDTHS[paper], "height": 900})
            heads = page.evaluate(HEADS)
            assert len(heads) == 12
            for text, color, background, clipped in heads:
                assert color == "rgb(0, 0, 0)", text
                assert background == "rgb(255, 255, 255)", text
                assert not clipped, text
            pdf = page.pdf(format=paper, landscape=True, prefer_css_page_size=True)
            assert len(re.findall(rb"/Type\s*/Page\b", pdf)) == 1
        finally:
            browser.close()
