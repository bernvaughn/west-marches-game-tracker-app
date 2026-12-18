"""Browser test for the live XP note on the new-character form (U667).

Runs against a static fixture served by page.route. No live_server needed.
"""

import json
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

from player_characters.xp_levels import XP_THRESHOLDS

ORIGIN = "http://fixture.test"
BASE_DIR = Path(__file__).resolve().parent.parent.parent.parent
TABLE = json.dumps({str(k): v for k, v in XP_THRESHOLDS.items()})

HTML = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>XP fixture</title>
<script src="/static/js/character_form.js" defer></script></head>
<body>
<label for="id_level">Level</label>
<input type="number" id="id_level" name="level" value="1">
<label for="id_xp">XP</label>
<input type="number" id="id_xp" name="xp" data-level-xp='{TABLE}' data-level-input="id_level"
  aria-describedby="id_xp_helptext">
<div id="id_xp_helptext">Level 1 starts at 0 XP.</div>
</body></html>"""


def _serve(page):
    def static(route):
        path = BASE_DIR / route.request.url.split(ORIGIN)[1].lstrip("/")
        route.fulfill(path=path, content_type="text/javascript")

    page.route(f"{ORIGIN}/static/**", static)
    page.route(f"{ORIGIN}/", lambda route: route.fulfill(body=HTML, content_type="text/html"))


@pytest.mark.browser
@pytest.mark.story("U667")
def test_note_follows_level_by_keyboard():
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page()
        _serve(page)
        page.goto(f"{ORIGIN}/")
        page.wait_for_load_state("networkidle")
        note = page.locator("#id_xp_helptext")
        assert note.get_attribute("aria-live") == "polite"
        page.focus("#id_level")
        page.keyboard.press("Control+A")
        page.keyboard.type("20")
        assert note.inner_text() == "Level 20 starts at 355,000 XP."
        page.keyboard.press("Control+A")
        page.keyboard.type("1")
        assert note.inner_text() == "Level 1 starts at 0 XP."
        page.keyboard.press("Tab")
        assert page.evaluate("document.activeElement.id") == "id_xp"
        browser.close()
