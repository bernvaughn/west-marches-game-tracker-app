"""Browser test: the Inventory actions sit below the list without clipping or overlap."""

import pytest
from django.core.management import call_command
from django.test import Client
from django.urls import reverse

from player_characters.models import Character

MEASURE = """
() => {
  const box = document.querySelector('.wm-sheet-inventory-actions');
  const table = document.querySelector('.wm-sheet-inventory');
  window.scrollTo({top: document.documentElement.scrollHeight, behavior: 'instant'});
  const bar = document.querySelector('.wm-bottom-bar');
  const visible = el => el.getClientRects().length > 0;
  const ctrls = Array.from(box.querySelectorAll('a.btn, button, .form-check'))
    .filter(visible).map(e => e.getBoundingClientRect());
  return {
    ctrls: ctrls.map(r => ({l: r.left, r: r.right, t: r.top, b: r.bottom})),
    boxTop: box.getBoundingClientRect().top + window.scrollY,
    boxBottom: box.getBoundingClientRect().bottom,
    tableBottom: table ? table.getBoundingClientRect().bottom + window.scrollY : null,
    barTop: bar && visible(bar) ? bar.getBoundingClientRect().top : null,
    scrollWidth: document.documentElement.scrollWidth,
  };
}
"""


@pytest.mark.browser
@pytest.mark.story("U866")
@pytest.mark.parametrize("width", [390, 1280])
def test_actions_fit_below_the_list(transactional_db, live_server, width):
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
            page.locator('[data-wm-tab-key="inventory"]').click()
            page.locator("#sheet-inventory").wait_for()
            m = page.evaluate(MEASURE)
        finally:
            browser.close()
    assert m["ctrls"]
    assert m["scrollWidth"] <= width
    for c in m["ctrls"]:
        assert c["l"] >= 0 and c["r"] <= width, c
    for i, a in enumerate(m["ctrls"]):
        for b in m["ctrls"][i + 1 :]:
            apart = a["r"] <= b["l"] + 0.5 or b["r"] <= a["l"] + 0.5
            apart = apart or a["b"] <= b["t"] + 0.5 or b["b"] <= a["t"] + 0.5
            assert apart, (a, b)
    assert m["tableBottom"] is not None
    assert m["tableBottom"] <= m["boxTop"] + 0.5
    if width == 390 and m["barTop"] is not None:
        assert m["boxBottom"] <= m["barTop"] + 0.5
