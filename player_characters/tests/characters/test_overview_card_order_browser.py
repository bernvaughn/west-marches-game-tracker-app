"""Browser test: Overview cards are full width, Combat tiles fit, Play is last."""

import pytest
from django.core.management import call_command
from django.test import Client
from django.urls import reverse

from player_characters.models import Character

MEASURE = """
() => {
  const panel = document.querySelector('#sheet-tab-overview-panel');
  const w = sel => panel.querySelector(sel).getBoundingClientRect().width;
  const boxes = Array.from(panel.querySelectorAll(
    ':scope > .wm-sheet-box, :scope > [data-sheet-section]'));
  const last = boxes[boxes.length - 1];
  const tiles = Array.from(panel.querySelectorAll('.wm-sheet-combat .wm-sheet-stat'));
  const ctrls = Array.from(panel.querySelectorAll(
    '.wm-sheet-combat a.btn, .wm-sheet-combat button'))
    .filter(e => e.getClientRects().length).map(e => e.getBoundingClientRect());
  return {
    combat: w('[aria-labelledby="sheet-combat"]'),
    coins: w('[aria-labelledby="sheet-coins"]'),
    desc: w('[aria-labelledby="sheet-description"]'),
    lastIsPlay: !!last && (last.matches('[data-sheet-section="play"]')
      || !!last.querySelector('[data-sheet-section="play"]')),
    tileTops: tiles.slice(0, 4).map(t => Math.round(t.getBoundingClientRect().top)),
    ctrls: ctrls.map(r => ({l: r.left, r: r.right, t: r.top, b: r.bottom})),
    scrollWidth: document.documentElement.scrollWidth,
  };
}
"""


@pytest.mark.browser
@pytest.mark.story("U867")
@pytest.mark.parametrize("width", [390, 1280])
def test_overview_layout(transactional_db, live_server, width):
    call_command("seed_demo", verbosity=0)
    character = Character.objects.get(club__slug="demo", name="Aria Windrunner")
    client = Client()
    client.force_login(character.owner.user)
    session_id = client.cookies["sessionid"].value
    url = live_server.url + reverse("characters:detail", args=["demo", character.pk])

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": width, "height": 844})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(url)
            page.wait_for_load_state("networkidle")
            m = page.evaluate(MEASURE)
        finally:
            browser.close()
    assert m["scrollWidth"] <= width
    assert abs(m["combat"] - m["coins"]) <= 1
    assert abs(m["desc"] - m["coins"]) <= 1
    assert m["lastIsPlay"]
    if width == 1280:
        assert len(set(m["tileTops"])) == 1
    for c in m["ctrls"]:
        assert c["l"] >= 0 and c["r"] <= width, c
    for i, a in enumerate(m["ctrls"]):
        for b in m["ctrls"][i + 1 :]:
            apart = a["r"] <= b["l"] + 0.5 or b["r"] <= a["l"] + 0.5
            apart = apart or a["b"] <= b["t"] + 0.5 or b["b"] <= a["t"] + 0.5
            assert apart, (a, b)
