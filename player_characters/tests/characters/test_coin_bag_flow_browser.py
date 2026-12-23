"""Browser test: the coin bag flow on the real result page (modal + full page).

A coin bag (deterministic min == max range) is awarded to a character and
opened. On both the modal (htmx) and the full result page (plain POST) the
test checks that the digit wheels build and settle, the live region reads
"You received <amount>.", and Replay replays without POSTing to the server.

Also covers reduced motion (settles at once), a bag with items + coins
(items pop while wheels spin), and a 0 cp roll (no coin block, friendly
message).

Pattern: ``test_container_open_browser.py`` (live_server, session cookie,
polling via page.evaluate because the CSP blocks wait_for_function).
"""

import time
from unittest.mock import patch

import pytest
from browser_env import wait_for_expression
from django.core.management import call_command
from django.test import Client
from django.urls import reverse
from playwright.sync_api import sync_playwright

from accounts.models import User
from items.models import Item
from items.tests.factories import add_slot, make_coin_bag
from ledger.services import Line, record
from player_characters.models import Character

DEMO_CLUB_SLUG = "demo"
DEMO_PLAYER_EMAIL = "alice@example.com"

MODAL = "#app-modal .modal-content"
OPEN_RESULT = "[data-wm-open-result]"
COINS = "[data-wm-coins]"
COINS_STATE = "[data-wm-coins-state]"
COINS_STATE_ATTR = "data-wm-coins-state"
COIN_GROUP = "[data-wm-coin-wheels] .wm-coin-group"
COIN_TEXT = "[data-wm-coins-text]"
LIVE = "[data-wm-live]"
REVEAL_ITEM = "[data-wm-reveal-item]"

# Deterministic bag: min == max (no step) so the roll is known without
# touching the rng. 53731 cp = 537 gp 3 sp 1 cp.
BAG_NAME = "Test Coin Bag"
BAG_CP = 53731
COIN_TEXT_EXPECTED = "+537 gp 3 sp 1 cp"
LIVE_TEXT_EXPECTED = "You received 537 gp 3 sp 1 cp."
COIN_PARTS_EXPECTED = [["gp", 537], ["sp", 3], ["cp", 1]]


def _seed_demo():
    # Seed emails can race with session writes on the shared SQLite test database.
    with patch("mail.sending.schedule_send"):
        call_command("seed_demo", verbosity=0)


def _session_id(user):
    """Log in server-side and return the session cookie for Playwright."""
    client = Client()
    client.force_login(user)
    return client.cookies["sessionid"].value


def _wait_for(page, expression, timeout=8.0):
    # The app CSP has no unsafe-eval, so page.wait_for_function cannot run.
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if page.evaluate(expression):
            return
        page.wait_for_timeout(50)
    raise AssertionError(f"Timed out waiting for: {expression}")


def _award(character, item, quantity=1, actor=None):
    return record(character, "award", [Line(item=item, quantity=quantity)], actor=actor)


def _detail_url(club_slug, character):
    return reverse("characters:detail", kwargs={"club_slug": club_slug, "pk": character.pk})


def _open_url(club_slug, character, item):
    return reverse(
        "characters:open_container",
        kwargs={"club_slug": club_slug, "pk": character.pk, "item_pk": item.pk},
    )


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


def _open_bag(page, live_server, character, bag):
    """Open the bag through its inventory row menu."""
    page.goto(live_server.url + _detail_url(DEMO_CLUB_SLUG, character))
    page.wait_for_load_state("networkidle")
    page.locator('[data-wm-tab-key="inventory"]').click()

    row = page.locator(f'tr:has-text("{bag.name}")')
    row.locator(".wm-row-menu-toggle").click()
    row.locator('.wm-row-menu button:has-text("Open")').click()
    page.wait_for_selector(MODAL, state="visible", timeout=5000)


def _opened_modal(page, live_server, character, bag):
    _open_bag(page, live_server, character, bag)
    page.wait_for_selector("[data-wm-coins-built]", timeout=5000)
    page.wait_for_selector(COINS_STATE, timeout=10000)


def _assert_wheels(page, parts=COIN_PARTS_EXPECTED):
    """Digit wheels match the stored parts: one group per part, digits match,
    no leading zeros."""
    info = page.evaluate(
        """() => {
          const block = document.querySelector('[data-wm-coins]');
          const parts = JSON.parse(block.getAttribute('data-wm-coin-parts'));
          const groups = Array.from(
            document.querySelectorAll('[data-wm-coin-wheels] .wm-coin-group')
          );
          return {
            groups: groups.length,
            perGroup: groups.map(g => {
              const wheels = Array.from(g.querySelectorAll('.wm-coin-wheel'));
              return {
                unit: g.querySelector('.wm-coin-unit [aria-hidden="true"]').textContent,
                digits: wheels.map(w => w.getAttribute('data-wm-digit')).join(''),
                wheels: wheels.length,
              };
            }),
            allSettled: Array.from(document.querySelectorAll('.wm-coin-wheel'))
              .every(w => w.getAttribute('data-wm-wheel-state') === 'settled'),
          };
        }"""
    )
    assert info["groups"] == len(parts), f"expected {len(parts)} groups, got {info['groups']}"
    for i, (unit, amount) in enumerate(parts):
        got = info["perGroup"][i]
        assert got["unit"] == unit, f"group {i} unit {got['unit']} != {unit}"
        assert got["digits"] == str(amount), (
            f"group {i} digits {got['digits']} != {amount} (leading zeros?)"
        )
        assert got["wheels"] == len(str(amount)), (
            f"group {i} wheels {got['wheels']} != {len(str(amount))}"
        )
    assert info["allSettled"], "not all wheels settled"


def _assert_live_reachable(page):
    """The live region must not sit inside an aria-hidden wrapper."""
    hidden = page.evaluate(
        """() => {
          const live = document.querySelector('[data-wm-live]');
          if (!live) return true;
          let node = live.parentElement;
          while (node) {
            if (node.getAttribute('aria-hidden') === 'true') return true;
            node = node.parentElement;
          }
          return false;
        }"""
    )
    assert not hidden, 'live region has an aria-hidden="true" ancestor'


def _assert_live_and_text(page):
    wait_for_expression(
        page,
        f'document.querySelector("{LIVE}").textContent.includes({LIVE_TEXT_EXPECTED!r})',
        timeout=10.0,
    )
    live = page.locator(LIVE)
    assert LIVE_TEXT_EXPECTED in live.text_content()
    text = page.locator(COIN_TEXT)
    assert text.evaluate("(el) => getComputedStyle(el).clipPath") == "inset(50%)"
    assert text.evaluate("(el) => !el.closest('[aria-hidden=true]')")
    dot_classes = f"{COINS} :is(.coin, .coin-pp, .coin-gp, .coin-sp, .coin-cp)"
    assert page.locator(dot_classes).count() == 0
    assert COIN_TEXT_EXPECTED in text.text_content()
    _assert_live_reachable(page)


# ---------------------------------------------------------------------------
# modal
# ---------------------------------------------------------------------------


@pytest.mark.browser
@pytest.mark.story("U200")
@pytest.mark.parametrize(
    "viewport", [{"width": 1280, "height": 800}, {"width": 390, "height": 800}]
)
def test_coin_bag_modal_wheels_settle_and_live_text(viewport, transactional_db, live_server):
    """Modal: wheels settle, digits match the stored parts, live text reads
    the amount, Replay replays without a POST."""
    _seed_demo()
    user = User.objects.get(email=DEMO_PLAYER_EMAIL)
    character = Character.objects.get(club__slug=DEMO_CLUB_SLUG, name__startswith="Aria")
    session_id = _session_id(user)

    bag = make_coin_bag(character.club, name=BAG_NAME, min_cp=BAG_CP, max_cp=BAG_CP)
    _award(character, bag, actor=user)

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport=viewport, color_scheme="dark")
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        post_requests = []
        page.on(
            "request",
            lambda req: post_requests.append(req) if req.method == "POST" else None,
        )
        try:
            _opened_modal(page, live_server, character, bag)

            assert page.locator("html").get_attribute("data-bs-theme") == "dark"
            _assert_wheels(page)
            _assert_live_and_text(page)

            # Replay clears state then settles again, makes no POST request.
            post_requests.clear()
            # The control can still say Skip after the coin wheels settle.
            page.locator(MODAL).get_by_role("button", name="Replay", exact=True).click(timeout=5000)

            _wait_for(
                page,
                f'!document.querySelector("{COINS}").hasAttribute("{COINS_STATE_ATTR}")',
            )
            page.wait_for_selector(COINS_STATE, timeout=10000)
            _assert_wheels(page)

            assert len(post_requests) == 0, f"Replay made {len(post_requests)} POST request(s)"
        finally:
            browser.close()


# ---------------------------------------------------------------------------
# full page (plain POST, no HX-Request)
# ---------------------------------------------------------------------------


@pytest.mark.browser
def test_coin_bag_full_page_wheels_settle_and_live_text(transactional_db, live_server):
    """Full result page (plain POST): wheels settle and live text reads the
    amount. No modal shown.bs.modal, so the spinner starts at once."""
    _seed_demo()
    user = User.objects.get(email=DEMO_PLAYER_EMAIL)
    character = Character.objects.get(club__slug=DEMO_CLUB_SLUG, name__startswith="Aria")
    session_id = _session_id(user)

    bag = make_coin_bag(character.club, name=BAG_NAME, min_cp=BAG_CP, max_cp=BAG_CP)
    _award(character, bag, actor=user)

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        # Django CSRF compares the csrfmiddlewaretoken POST field with the
        # csrftoken cookie, so both must be present and equal.
        context.add_cookies(
            [
                {"name": "sessionid", "value": session_id, "url": live_server.url},
                {"name": "csrftoken", "value": "testtoken", "url": live_server.url},
            ]
        )
        page = context.new_page()
        try:
            page.goto(live_server.url + _detail_url(DEMO_CLUB_SLUG, character))
            page.wait_for_load_state("networkidle")

            # Submit the open form as a plain POST (no HX-Request) so the full
            # result page loads. The csrftoken cookie is HttpOnly, so read the
            # token from the rendered hidden input (same value as the cookie).
            page.evaluate(
                """(url) => {
                  const form = document.createElement('form');
                  form.method = 'POST';
                  form.action = url;
                  const input = document.createElement('input');
                  input.type = 'hidden';
                  input.name = 'csrfmiddlewaretoken';
                  const el = document.querySelector('input[name="csrfmiddlewaretoken"]');
                  input.value = el ? el.value : '';
                  form.appendChild(input);
                  document.body.appendChild(form);
                  form.submit();
                }""",
                _open_url(DEMO_CLUB_SLUG, character, bag),
            )
            page.wait_for_load_state("networkidle")

            page.wait_for_selector("[data-wm-coins-built]", timeout=5000)
            page.wait_for_selector(COINS_STATE, timeout=10000)

            _assert_wheels(page)
            _assert_live_and_text(page)
        finally:
            browser.close()


# ---------------------------------------------------------------------------
# reduced motion
# ---------------------------------------------------------------------------


@pytest.mark.browser
def test_coin_bag_reduced_motion_settles_at_once(transactional_db, live_server):
    """Reduced motion: wheels show the final digits at once, no spin, settled
    immediately."""
    _seed_demo()
    user = User.objects.get(email=DEMO_PLAYER_EMAIL)
    character = Character.objects.get(club__slug=DEMO_CLUB_SLUG, name__startswith="Aria")
    session_id = _session_id(user)

    bag = make_coin_bag(character.club, name=BAG_NAME, min_cp=BAG_CP, max_cp=BAG_CP)
    _award(character, bag, actor=user)

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(
            viewport={"width": 1280, "height": 800}, reduced_motion="reduce"
        )
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            _opened_modal(page, live_server, character, bag)

            # No animations running, settled at once.
            anim_count = page.evaluate(
                """() => {
                  let n = 0;
                  document.querySelectorAll('.wm-coin-strip').forEach(s => {
                    n += s.getAnimations ? s.getAnimations().length : 0;
                  });
                  return n;
                }"""
            )
            assert anim_count == 0, f"expected no animations, got {anim_count}"

            _wait_for(
                page,
                'document.querySelector("'
                + COINS
                + '").getAttribute("'
                + COINS_STATE_ATTR
                + '") === "settled"',
            )
            _assert_wheels(page)
            _assert_live_and_text(page)
        finally:
            browser.close()


# ---------------------------------------------------------------------------
# bag with items + coins
# ---------------------------------------------------------------------------


@pytest.mark.browser
def test_coin_bag_with_items_and_coins(transactional_db, live_server):
    """Bag with a slot (always hits) and a coin range: items pop while wheels
    spin, both finish, live text names the items and the coins."""
    _seed_demo()
    user = User.objects.get(email=DEMO_PLAYER_EMAIL)
    character = Character.objects.get(club__slug=DEMO_CLUB_SLUG, name__startswith="Aria")
    session_id = _session_id(user)

    bag = make_coin_bag(character.club, name="Coin Bag with Item", min_cp=BAG_CP, max_cp=BAG_CP)
    sword = Item.objects.create(club=character.club, name="Sword", value_cp=100)
    add_slot(bag, [(sword, 1, 1, 1)], chance_pct=100)
    _award(character, bag, actor=user)

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            _opened_modal(page, live_server, character, bag)

            page.wait_for_selector(REVEAL_ITEM, timeout=5000)
            items = page.locator(REVEAL_ITEM)
            assert items.count() == 1
            assert "Sword" in items.nth(0).text_content()

            _assert_wheels(page)
            _assert_live_and_text(page)
            assert "Sword" in page.locator(LIVE).text_content()
        finally:
            browser.close()


# ---------------------------------------------------------------------------
# 0 cp roll
# ---------------------------------------------------------------------------


@pytest.mark.browser
def test_coin_bag_zero_cp_roll(transactional_db, live_server, monkeypatch):
    """0 cp roll: no coin block, no coin wheels, friendly message."""
    _seed_demo()
    user = User.objects.get(email=DEMO_PLAYER_EMAIL)
    character = Character.objects.get(club__slug=DEMO_CLUB_SLUG, name__startswith="Aria")
    session_id = _session_id(user)

    bag = make_coin_bag(character.club, name="Zero Coin Bag", min_cp=0, max_cp=10)
    _award(character, bag, actor=user)

    # Force roll_coins to return 0 so the bag pays out no coins.
    monkeypatch.setattr(
        "items.containers.roll_coins",
        lambda min_cp, max_cp, step, rng: 0,
    )

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            _open_bag(page, live_server, character, bag)

            # No coin block, no coin wheels.
            assert page.locator(COINS).count() == 0
            assert page.locator("[data-wm-coin-wheels] .wm-coin-wheel").count() == 0

            # Friendly message instead.
            content = page.locator(MODAL)
            assert "Nothing was inside." in content.text_content()
        finally:
            browser.close()
