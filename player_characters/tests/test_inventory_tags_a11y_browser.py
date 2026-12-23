"""The sheet's Inventory tab: tags wrap with no sideways scroll, and the note pill is 24px."""

import pytest
from django.core.management import call_command
from django.urls import reverse

from items.models import Item, ItemTag
from ledger.services import Line, record
from player_characters.models import Character
from player_characters.notes import set_note
from tests.axe import assert_no_axe_violations, axe_violations
from tests.browser import session_cookie

TAGS = """
() => [...document.querySelectorAll('.wm-inv-tags')].map(t => ({
  over: t.scrollWidth - t.clientWidth, overflowX: getComputedStyle(t).overflowX
}))
"""
FISH_LINES = """
() => {
  const row = [...document.querySelectorAll('.wm-sheet-inventory tbody tr')]
    .find(tr => tr.innerText.includes('Many Tag Fish'));
  const pills = [...row.querySelectorAll('.wm-inv-tags .wm-trait')];
  return {
    count: pills.length,
    lines: new Set(pills.map(p => Math.round(p.getBoundingClientRect().top))).size,
  };
}
"""
PILLS = """
() => [...document.querySelectorAll('.wm-note-pill')].map(p => p.getBoundingClientRect().height)
"""
PAGE = """
() => ({doc: document.documentElement.scrollWidth,
  box: (b => b.scrollWidth - b.clientWidth)(document.querySelector('.wm-sheet-inventory'))})
"""


@pytest.mark.browser
@pytest.mark.story("U888")
@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("width", [390, 1280])
def test_inventory_tags_wrap_and_note_pill_is_big_enough(
    transactional_db, live_server, width, scheme
):
    call_command("seed_demo", verbosity=0)
    character = Character.objects.get(club__slug="demo", name="Aria Windrunner")
    club = character.club
    fish = Item.objects.create(club=club, name="Many Tag Fish")
    for i in range(30):
        fish.tags.add(ItemTag.objects.create(club=club, name=f"long tag name {i}"))
    record(character, "adjustment", [Line(item=fish, quantity=1)])
    set_note(character, fish, "Keep it cold.", character.owner.user)
    session = session_cookie(character.owner.user)
    url = live_server.url + reverse("characters:detail", args=["demo", character.pk])

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": width, "height": 844}, color_scheme=scheme)
        context.add_cookies([{"name": "sessionid", "value": session, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(url + "?tab=inventory")
            page.wait_for_load_state("networkidle")
            assert_no_axe_violations(page, ["scrollable-region-focusable"])
            small = [
                node["html"]
                for v in axe_violations(page, ["target-size"])
                for node in v["nodes"]
                if "wm-note-pill" in node["html"]
            ]
            strips = page.evaluate(TAGS)
            fish_row = page.evaluate(FISH_LINES)
            pills = page.evaluate(PILLS)
            sizes = page.evaluate(PAGE)
        finally:
            browser.close()

    assert not small, small
    assert strips
    for strip in strips:
        assert strip["over"] <= 0
        assert strip["overflowX"] == "visible"
    assert fish_row["count"] == 30 and fish_row["lines"] > 1
    assert pills and all(h >= 24 for h in pills)
    assert sizes["doc"] <= width
    assert sizes["box"] <= 1
