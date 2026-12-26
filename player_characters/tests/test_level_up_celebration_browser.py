"""The level-up card on the sheet: centered, one controls row, shown once, dismissable."""

import pytest
from django.urls import reverse
from playwright.sync_api import expect, sync_playwright

from accounts.models import Membership
from player_characters.models import Character
from player_items.models import PlayerNotice
from tests.browser import new_page, session_cookie

CENTERS = """
() => {
  const mid = (el) => { const r = el.getBoundingClientRect(); return r.left + r.width / 2; };
  const card = document.querySelector('[data-wm-level-up]');
  const buttons = [...card.querySelectorAll('[data-wm-fanfare-controls] button')]
    .filter((b) => b.offsetParent !== null);
  const tops = new Set(buttons.map((b) => Math.round(b.getBoundingClientRect().top)));
  return {
    heading: mid(card.querySelector('h2')),
    star: mid(card.querySelector('.wm-reward-card')),
    controls: mid(card.querySelector('[data-wm-fanfare-controls]')),
    rows: tops.size,
    count: buttons.length,
  };
}
"""


def _character(club, player):
    owner = Membership.objects.get(user=player, club=club)
    return Character.objects.create(club=club, owner=owner, name="Aria", level=6, xp=14000)


@pytest.mark.browser
@pytest.mark.story("U1555")
def test_level_up_card_is_centered_shown_once_and_dismissable(
    transactional_db, live_server, club, player
):
    character = _character(club, player)
    url = reverse("characters:detail", kwargs={"club_slug": club.slug, "pk": character.pk})
    session = session_cookie(player)
    with sync_playwright() as pw:
        browser, page = new_page(pw, live_server, session, width=390, height=844)
        page.goto(live_server.url + url + "?leveled=6")
        page.wait_for_load_state("networkidle")
        card = page.locator("[data-wm-level-up]")
        expect(card).to_be_visible()
        pos = page.evaluate(CENTERS)
        assert abs(pos["heading"] - pos["star"]) <= 2
        assert abs(pos["heading"] - pos["controls"]) <= 2
        assert pos["rows"] == 1
        page.reload()
        page.wait_for_load_state("networkidle")
        expect(page.locator("[data-wm-level-up]")).to_have_count(0)
        page.goto(live_server.url + url + "?leveled=6")
        page.locator("[data-wm-level-up-dismiss]").click()
        expect(page.locator("[data-wm-level-up]")).to_have_count(0)
        browser.close()


@pytest.mark.browser
@pytest.mark.story("U1555")
def test_notices_box_hides_after_last_notice(transactional_db, live_server, club, player):
    character = _character(club, player)
    PlayerNotice.objects.create(
        membership=character.owner,
        club=club,
        character=character,
        kind=PlayerNotice.Kind.GENERIC,
        text="Hello",
    )
    url = reverse("characters:detail", kwargs={"club_slug": club.slug, "pk": character.pk})
    session = session_cookie(player)
    with sync_playwright() as pw:
        browser, page = new_page(pw, live_server, session, width=390, height=844)
        page.goto(live_server.url + url)
        page.wait_for_load_state("networkidle")
        box = page.locator('[data-sheet-section="player_notices"]')
        expect(box).to_be_visible()
        while page.get_by_role("button", name="Dismiss notice").count():
            row = page.locator("#sheet-notices li").first
            row_id = row.get_attribute("id")
            row.get_by_role("button", name="Dismiss notice").click()
            expect(page.locator(f"#{row_id}")).to_have_count(0)
        expect(box).to_be_hidden()
        browser.close()
