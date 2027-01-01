"""Browser test: Optional rows on the Ready card stay on one line on a phone."""

import pytest
from playwright.sync_api import expect, sync_playwright

from accounts.tests.test_sell_junk_browser import _seed
from tests.browser import new_page, session_cookie

ROWS = "#dashboard-card-ready li.wm-ready-row"

MEASURE = """li => {
  const box = el => { const r = el.getBoundingClientRect(); return [r.top, r.bottom, r.height]; };
  const icon = li.querySelector('svg, .bi, i');
  const link = li.querySelector('a');
  const button = li.querySelector('button');
  const boxes = [box(icon), box(link.parentElement)];
  if (button) boxes.push(box(button));
  return {
    boxes,
    li: box(li),
    link: box(link),
    button: button ? box(button) : null,
    scroll: document.documentElement.scrollWidth > document.documentElement.clientWidth,
  };
}"""


def _one_line(boxes):
    return max(b[0] for b in boxes) < min(b[1] for b in boxes)


@pytest.mark.browser
@pytest.mark.django_db
@pytest.mark.story("U2485")
def test_optional_rows_share_one_line_at_375(live_server, club, monkeypatch):
    monkeypatch.setattr("accounts.dashboard_ready.has_healing_potions", lambda *a: True)
    user, shop, character, item = _seed(club)
    session_id = session_cookie(user)

    with sync_playwright() as pw:
        browser, page = new_page(pw, live_server, session_id, width=375)
        try:
            page.goto(f"{live_server.url}/c/{club.slug}/accounts/dashboard/")
            page.wait_for_load_state("networkidle")

            describe = page.locator(ROWS, has_text="Describe your character")
            potions = page.locator(ROWS, has_text="Buy healing potions")
            expect(describe).to_have_count(1)
            expect(potions).to_have_count(1)

            for row, has_button in ((describe, True), (potions, False)):
                m = row.evaluate(MEASURE)
                assert _one_line(m["boxes"]), m
                assert not m["scroll"], m
                # The stretched link fills the row, so the row is the tap area.
                assert m["li"][2] >= 44, m
                if has_button:
                    assert m["button"][2] >= 44, m
                else:
                    assert m["button"] is None

            describe.locator("button").click()
            expect(describe).to_have_count(0, timeout=5000)
            assert page.url.rstrip("/").endswith("/accounts/dashboard")
        finally:
            browser.close()
