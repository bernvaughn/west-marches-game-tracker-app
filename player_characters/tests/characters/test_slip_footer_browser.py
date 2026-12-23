"""The slip footer never overlaps a pill and never clips (Letter width, print media)."""

import pytest
from django.urls import reverse

from play_tracker.tests import factories

pytestmark = [pytest.mark.browser, pytest.mark.story("U1042")]

CROWD = """() => {
  // Crowd the second slip so its pills need five rows in any font.
  const ul = document.querySelectorAll(".wm-slip-pills")[0];
  for (let i = 0; i < 12; i++) ul.append(ul.firstElementChild.cloneNode(true));
}"""

MEASURE = """() => [...document.querySelectorAll('.wm-slip')].map(s => {
  const box = e => { const r = e.getBoundingClientRect();
    return {top: r.top, bottom: r.bottom, left: r.left, right: r.right}; };
  return {
    slip: box(s),
    foot: box(s.querySelector('.wm-slip-foot')),
    pills: [...s.querySelectorAll('.wm-pill')].map(box),
    pad: parseFloat(getComputedStyle(s).paddingBottom),
  };
})"""


def _overlap(a, b):
    return (
        a["left"] < b["right"]
        and b["left"] < a["right"]
        and a["top"] < b["bottom"]
        and b["top"] < a["bottom"]
    )


def test_footer_clears_pills(live_server, login, club, player, character):
    from playwright.sync_api import sync_playwright

    first = factories.wizard(club, character.owner)
    long = factories.warlock(club, character.owner, level=11)
    long.name = "Wren Thistledown"
    long.species = "Half-Elf of the Silver Marches"
    long.save()
    character.name = "Zed"
    character.save()
    url = (
        live_server.url
        + reverse("characters:slips_print", args=[club.slug])
        + f"?characters={first.pk}&characters={long.pk}&characters={character.pk}"
    )
    session_id = login(player).cookies["sessionid"].value
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 816, "height": 1056})
            page.context.add_cookies([{"name": "sessionid", "value": session_id, "url": url}])
            page.route("**/todo-badges/**", lambda route: route.abort())
            assert page.goto(url).status == 200
            page.wait_for_load_state("networkidle")
            page.emulate_media(media="print")
            page.evaluate("document.fonts.ready")
            page.evaluate(CROWD)
            slips = page.evaluate(MEASURE)
        finally:
            browser.close()
    assert len(slips) == 3
    row_rows = {}
    for s in slips:
        assert not any(_overlap(s["foot"], p) for p in s["pills"])
        assert s["foot"]["bottom"] <= s["slip"]["bottom"] - s["pad"] + 0.5
        rows = len({round(p["top"]) for p in s["pills"]})
        key = round(s["slip"]["top"])
        row_rows[key] = max(row_rows.get(key, 0), rows)
    short_rows = [s for s in slips if row_rows[round(s["slip"]["top"])] <= 2]
    assert short_rows
    for s in short_rows:
        assert abs((s["slip"]["bottom"] - s["slip"]["top"]) - 168) < 0.5
