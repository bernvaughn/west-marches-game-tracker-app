"""Tests for the wheel result visibility fix on phone."""

import pytest
from django.template.loader import render_to_string
from django.urls import reverse

from downtime import services
from ledger.tests.helpers import coin_plain

pytestmark = [pytest.mark.django_db, pytest.mark.story("D3")]


class FirstEntryRng:
    """Always picks the first entry, so the spin is not random."""

    def random(self):
        return 0.0


def test_result_body_has_data_wheel_result_and_aria_live(character, action, entries):
    """The result body template includes data-wheel-result and aria-live."""
    services.award(character, 3)
    result = services.spend(character, action, None)

    html = render_to_string(
        "downtime/play/_result_body.html",
        {"result": result, "entry": result.entry, "items": [], "balance": 2},
    )
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "html.parser")
    result_div = soup.select_one("[data-wheel-result]")
    assert result_div is not None
    assert result_div.get("aria-live") == "polite"
    assert result_div.get("tabindex") == "-1"
    assert result_div.has_attr("class") and "wm-wheel-result" in result_div["class"]


def test_result_body_shows_prize_text(character, action, entries):
    """The result body shows the prize text (coins and label)."""
    services.award(character, 3)
    # The spin is random, so pin it to the first entry ("Bread", 10 cp).
    result = services.spend(character, action, None, FirstEntryRng())

    html = coin_plain(
        render_to_string(
            "downtime/play/_result_body.html",
            {"result": result, "entry": result.entry, "items": [], "balance": 2},
        )
    )
    assert "Bread" in html
    assert "1 sp" in html  # coins rendered via coins filter
    assert "sp" in html or "gp" in html or "cp" in html


def test_replay_modal_renders_with_wheel_and_result(
    login, club, player, character, action, entries
):
    """The replay modal renders both the wheel and the result body."""
    services.award(character, 3)
    result = services.spend(character, action, None)

    # The replay endpoint includes spin=True, so the wheel is rendered
    url = reverse("downtime:replay", args=[club.slug, result.pk])
    r = login(player).get(url, HTTP_HX_REQUEST="true")
    assert r.status_code == 200
    body = r.content.decode()
    assert "data-downtime-wheel" in body
    assert "data-wheel-result" in body
    assert result.entry.label in body


# Browser test that runs the real page and asserts the result is visible
# in the modal body after the spin completes.
@pytest.mark.browser
@pytest.mark.story("U902")
@pytest.mark.parametrize(
    ("width", "height", "reduced"),
    [
        (390, 844, False),
        (360, 844, False),
        (320, 568, False),
        (844, 390, False),
        (844, 390, True),
    ],
)
def test_wheel_result_visible_in_modal_body(
    transactional_db, live_server, monkeypatch, width, height, reduced
):
    """After a spin, the prize text is fully visible inside the modal body at phone widths."""
    from django.core.management import call_command
    from playwright.sync_api import sync_playwright

    from accounts.models import User

    # Pin the spin to the first entry, so the result has the same size on every run.
    monkeypatch.setattr("downtime.services.secrets.SystemRandom", FirstEntryRng)
    call_command("seed_demo", verbosity=0)
    user = User.objects.get(email="alice@example.com")

    def _session_id(u):
        from django.test import Client

        client = Client()
        client.force_login(u)
        return client.cookies["sessionid"].value

    session_id = _session_id(user)

    def _wait_for(page, expression, timeout=5.0):
        import time

        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if page.evaluate(expression):
                return
            page.wait_for_timeout(50)
        raise AssertionError(f"Timed out waiting for: {expression}")

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(
            viewport={"width": width, "height": height},
            reduced_motion="reduce" if reduced else "no-preference",
        )
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(f"{live_server.url}/c/demo/downtime/")
            page.wait_for_load_state("networkidle")

            # Click "Start" on "Work at a bakery"
            page.locator(
                'li.wm-chalk-job:has(h3:has-text("Work at a bakery")) '
                "form[hx-post] button[type=submit]"
            ).click()

            # Wait for the result modal to appear with the wheel
            page.wait_for_selector(
                "#app-modal .modal-content [data-downtime-wheel]",
                state="attached",
                timeout=10000,
            )

            # Wait for the spin to finish and the result to be revealed.
            # The JS first un-hides the result element and scrolls it into view,
            # then htmx swaps it for the server copy (outerHTML), which drops
            # data-result-url. Wait for that swapped element so the boxes below
            # are measured on a live node that will not be detached under us.
            page.wait_for_selector(
                "#app-modal [data-wheel-result]:not([data-result-url]):not([hidden])",
                state="visible",
                timeout=15000,
            )
            # A close-roll line, when present, is revealed with its text.
            for line in page.locator("#app-modal [data-wheel-close]").all():
                assert line.inner_text().startswith("So close!")

            # Wait for the smooth scroll to finish: poll the modal body's
            # scrollTop until it has not changed for 300 ms.
            _wait_for(
                page,
                """
                (() => {
                  const b = document.querySelector('#app-modal .modal-body');
                  const now = performance.now();
                  if (window.__lastTop !== b.scrollTop) {
                    window.__lastTop = b.scrollTop;
                    window.__since = now;
                    return false;
                  }
                  return now - window.__since >= 300;
                })()
                """,
            )

            # Get the bounding boxes of the result element and the modal body
            result_box = page.locator("#app-modal [data-wheel-result]").bounding_box()
            body_box = page.locator("#app-modal .modal-body").bounding_box()

            assert result_box is not None, "Result element not found"
            assert body_box is not None, "Modal body not found"

            # The result should be fully inside the modal body's visible area
            assert result_box["y"] >= body_box["y"], (
                f"Result top ({result_box['y']}) is above modal body top ({body_box['y']})"
            )
            assert result_box["y"] + result_box["height"] <= body_box["y"] + body_box["height"], (
                f"Result bottom ({result_box['y'] + result_box['height']}) "
                f"is below modal body bottom ({body_box['y'] + body_box['height']})"
            )

            # Also verify the result contains some prize text (label, coins, or items)
            result_text = page.locator("#app-modal [data-wheel-result]").text_content()
            # The result should have some meaningful text (label, coins, items, or downtime points)
            assert result_text.strip(), "Result text is empty"
            assert "downtime point" in result_text

            if height == 390:
                # Sideways phone: the wheel, the result and "Spin again" all show, no scroll.
                svg = page.locator("#app-modal [data-downtime-wheel] svg").bounding_box()
                assert svg["y"] >= body_box["y"]
                assert svg["y"] + svg["height"] <= body_box["y"] + body_box["height"] + 1
                assert page.evaluate(
                    "(() => { const b = document.querySelector('#app-modal .modal-body');"
                    " return b.scrollHeight <= b.clientHeight + 1; })()"
                )
                again = page.locator("#app-modal .wm-watch-again").first.bounding_box()
                assert again is not None and again["y"] + again["height"] <= height
                page.locator("#app-modal .wm-wheel-legend-fold > summary").click()
                assert page.locator("#app-modal .wm-wheel-legend").is_visible()
        finally:
            browser.close()


@pytest.mark.story("U975")
@pytest.mark.browser
@pytest.mark.parametrize("width", [390, 1280])
@pytest.mark.parametrize("mode", ["spin", "skip", "reduced"])
def test_win_lands_and_next_job_in_view(transactional_db, live_server, width, mode):
    """After the stop the slice is highlighted, the label shows, and the next job is in view."""
    from django.core.management import call_command
    from django.test import Client
    from playwright.sync_api import sync_playwright

    from accounts.models import User

    call_command("seed_demo", verbosity=0)
    client = Client()
    client.force_login(User.objects.get(email="alice@example.com"))
    session_id = client.cookies["sessionid"].value

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(
            viewport={"width": width, "height": 844},
            reduced_motion="reduce" if mode == "reduced" else "no-preference",
        )
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(f"{live_server.url}/c/demo/downtime/")
            page.wait_for_load_state("networkidle")
            page.locator(
                'li.wm-chalk-job:has(h3:has-text("Work at a bakery")) '
                "form[hx-post] button[type=submit]"
            ).click()
            fig = "#app-modal [data-downtime-wheel]"
            page.wait_for_selector(fig, state="attached", timeout=10000)
            if mode == "skip":
                page.locator("#app-modal [data-wheel-skip]").click(timeout=3000)
            page.wait_for_selector(f"{fig}.wm-wheel--landed", state="attached", timeout=15000)
            win = page.locator("#app-modal [data-wheel-win]")
            assert win.is_visible()
            assert win.inner_text().strip()
            link = page.locator("#app-modal .modal-footer .wm-next-job")
            assert link.count() == 1
            box = link.bounding_box()
            assert box is not None
            assert 0 <= box["y"] and box["y"] + box["height"] <= 844
        finally:
            browser.close()


def _context(request_factory_user, club, result, spin):
    from django.test import RequestFactory

    from downtime.views.play import _result_context

    req = RequestFactory().get("/")
    req.club = club
    req.membership = None
    return _result_context(req, result, spin=spin)


@pytest.mark.story("U975")
def test_result_context_has_balance_before_and_after(club, player, character, action, entries):
    """Both purse balances come from the ledger at the time of the result."""
    services.award(character, 3)
    result = services.spend(character, action, None, FirstEntryRng())
    ctx = _context(player, club, result, spin=False)
    assert ctx["coin_after"] - ctx["coin_before"] == 10
    assert ctx["coin_before"] >= 0


@pytest.mark.story("U975")
def test_result_context_old_result_ignores_later_awards(club, player, character, action, entries):
    from ledger import services as ledger_services

    services.award(character, 3)
    result = services.spend(character, action, None, FirstEntryRng())
    before = _context(player, club, result, spin=False)
    ledger_services.record(character, "award", [ledger_services.Line(coins=500)])
    after = _context(player, club, result, spin=False)
    assert ledger_services.coin_balance(character) >= 510
    assert (after["coin_before"], after["coin_after"]) == (
        before["coin_before"],
        before["coin_after"],
    )


@pytest.mark.story("U975")
def test_result_context_no_ledger_entry_has_no_balances(club, player, character, action, entries):
    services.award(character, 3)
    result = services.spend(character, action, None, FirstEntryRng())
    type(result).objects.filter(pk=result.pk).update(ledger_entry=None)
    result.refresh_from_db()
    ctx = _context(player, club, result, spin=False)
    assert ctx["coin_before"] is None and ctx["coin_after"] is None


@pytest.mark.story("U975")
def test_data_fanfare_only_when_not_spinning(club, player, character, action, entries):
    services.award(character, 3)
    result = services.spend(character, action, None, FirstEntryRng())
    for spin, expected in ((True, False), (False, True)):
        ctx = _context(player, club, result, spin=spin)
        ctx.update(club=club, wheel=None)
        html = render_to_string("downtime/play/_result_body.html", ctx)
        assert "wm-reward-card--coins" in html
        assert ("data-fanfare" in html) is expected


@pytest.mark.story("U902")
def test_css_has_sideways_phone_block():
    """The stylesheet holds the sideways rule with dvh and a scroll margin."""
    from pathlib import Path

    css = Path("static/css/areas/downtime.css").read_text()
    block = css[css.index("(U902)") :]
    assert "(orientation: landscape) and (max-height: 480px)" in block
    assert "dvh" in block
    assert "scroll-margin-bottom" in block


@pytest.mark.story("U902")
def test_wheel_legend_lists_every_slice_inside_the_fold(
    login, club, player, character, action, entries
):
    """Every slice label is in the legend, which sits in an open details element."""
    from bs4 import BeautifulSoup

    services.award(character, 3)
    result = services.spend(character, action, None)
    url = reverse("downtime:replay", args=[club.slug, result.pk])
    r = login(player).get(url, HTTP_HX_REQUEST="true")
    soup = BeautifulSoup(r.content.decode(), "html.parser")
    fold = soup.select_one("details.wm-wheel-legend-fold")
    assert fold is not None and fold.has_attr("open")
    assert fold.select_one("summary")
    legend = len(fold.select(".wm-wheel-legend li"))
    assert legend == len(entries)
    assert legend >= len(soup.select(".wm-wheel-label"))
