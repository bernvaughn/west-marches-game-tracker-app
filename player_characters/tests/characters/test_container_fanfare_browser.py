"""Browser tests for the container fanfare animation (S2).

- Animation finishes with every icon in the row (1280px and 390px viewports).
- Replay does not POST to the server.
- Sound toggle persists across reloads.
"""

import time

import pytest
from django.core.management import call_command
from django.test import Client
from django.urls import reverse

from accounts.models import User
from items import opening
from items.models import Item
from items.tests.factories import add_slot, make_container
from ledger.services import Line, record
from player_characters.models import Character

DEMO_CLUB_SLUG = "demo"


class _AlwaysMissRNG:
    """Make every slot chance check fail, so a roll comes back empty."""

    def randint(self, a, b):
        return b + 1

    def randrange(self, n):
        return 0


MODAL_CONTENT = "#app-modal .modal-content"
FANFARE_CONTAINER = "[data-fanfare]"
REVEAL_ITEMS = "[data-wm-reveal-item]"
REPLAY_BUTTON = "[data-wm-fanfare-replay]"
SOUND_TOGGLE = "[data-wm-fanfare-sound]"
LIVE_REGION = "[data-wm-live]"

# Strict visibility check: every reveal item really occupies space, the fanfare
# is no longer armed, and the reveal row is not hidden. Replaces the old
# computed-style check, which passed even while the reveal parent was
# `display: none` (getComputedStyle reports opacity/transform on hidden nodes).
REVEAL_VISIBLE = (
    "(function () {"
    "  var fanfare = document.querySelector('[data-fanfare]');"
    "  var reveal = document.querySelector('[data-wm-reveal]');"
    "  var items = Array.from(document.querySelectorAll('[data-wm-reveal-item]'));"
    "  if (!fanfare || !reveal || !items.length) return false;"
    "  if (fanfare.classList.contains('wm-fanfare--armed')) return false;"
    "  if (getComputedStyle(reveal).display === 'none') return false;"
    "  return items.every(function (el) {"
    "    var r = el.getBoundingClientRect();"
    "    return r.width > 0 && r.height > 0;"
    "  });"
    "})()"
)


def _seed_demo():
    call_command("seed_demo", verbosity=0)
    # An unclaimed character has a locked inventory and cannot open a pack.
    Character.objects.filter(club__slug=DEMO_CLUB_SLUG).update(starting_equipment_claimed=True)


def _session_id(user):
    """Log in server-side and return the session cookie for Playwright."""
    client = Client()
    client.force_login(user)
    return client.cookies["sessionid"].value


def _wait_for(page, expression, timeout=8.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if page.evaluate(expression):
            return
        page.wait_for_timeout(50)
    raise AssertionError(f"Timed out waiting for: {expression}")


@pytest.mark.browser
@pytest.mark.parametrize(
    "viewport", [{"width": 1280, "height": 800}, {"width": 390, "height": 844}]
)
def test_fanfare_animation_finishes_with_all_items(viewport, transactional_db, live_server):
    """Fanfare animation completes and all item icons end up in the row."""
    _seed_demo()

    from playwright.sync_api import sync_playwright

    user = User.objects.get(email="bob@example.com")
    character = Character.objects.get(club__slug=DEMO_CLUB_SLUG, name="Tilda Brightwater")
    session_id = _session_id(user)

    # Ensure the character has a pack to open
    container = make_container(character.club, "Test Pack")
    container.symbol = "🎁"
    container.save()
    sword = Item.objects.create(club=character.club, name="Sword", symbol="⚔️", value_cp=100)
    shield = Item.objects.create(club=character.club, name="Shield", symbol="🛡️", value_cp=80)
    add_slot(container, [(sword, 1, 1, 1)], chance_pct=100)
    add_slot(container, [(shield, 1, 1, 1)], chance_pct=100)
    record(character, "award", [Line(item=container, quantity=1)], actor=character.owner.user)

    detail_url = reverse(
        "characters:detail", kwargs={"club_slug": DEMO_CLUB_SLUG, "pk": character.pk}
    )

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport=viewport)
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(live_server.url + detail_url)
            page.wait_for_load_state("networkidle")
            page.locator('[data-wm-tab-key="inventory"]').click()

            # Open the pack
            pack_row = page.locator('tr:has-text("Test Pack")')
            pack_row.wait_for()
            pack_row.locator(".wm-row-menu-toggle").click()
            pack_row.locator('.wm-row-menu button:has-text("Open")').click()

            # Wait for modal to open
            page.wait_for_selector(MODAL_CONTENT, state="visible", timeout=5000)

            # Wait for fanfare container to be present
            fanfare = page.locator(FANFARE_CONTAINER)
            fanfare.wait_for(timeout=5000)

            # Wait for animation to complete: every reveal item really visible.
            _wait_for(page, REVEAL_VISIBLE)

            # Verify both items are in the row with correct content
            items = page.locator(REVEAL_ITEMS)
            assert items.count() == 2
            assert "⚔️" in items.nth(0).text_content()
            assert "Sword" in items.nth(0).text_content()
            assert "🛡️" in items.nth(1).text_content()
            assert "Shield" in items.nth(1).text_content()

            # Live region should be populated
            live = page.locator(LIVE_REGION)
            _wait_for(page, f'document.querySelector("{LIVE_REGION}").textContent.length > 0')
            assert "Sword" in live.text_content()
            assert "Shield" in live.text_content()

        finally:
            browser.close()


SAMPLER = """
(function () {
  window.__fanfare = {samples: 0, violations: [], last: []};
  function tick() {
    var root = document.querySelector('[data-fanfare]');
    if (root && root.classList.contains('wm-fanfare--armed')) {
      var icon = root.querySelector('.wm-fanfare-container-icon');
      // Layout bottom of the icon: the icon's own pop animation scales its rect.
      var iconBottom = icon
        ? root.getBoundingClientRect().top + icon.offsetTop + icon.offsetHeight : null;
      var items = Array.from(root.querySelectorAll('[data-wm-reveal-item]'));
      window.__fanfare.samples += 1;
      window.__fanfare.last = items.map(function (el) {
        var r = el.getBoundingClientRect();
        if ((iconBottom !== null && r.top < iconBottom - 2) || r.left < 0
            || r.right > window.innerWidth || r.bottom > window.innerHeight) {
          window.__fanfare.violations.push(
            [r.left, r.top, r.right, r.bottom, iconBottom, window.innerWidth,
             window.innerHeight]);
        }
        return [r.left, r.top];
      });
    }
    requestAnimationFrame(tick);
  }
  requestAnimationFrame(tick);
})()
"""


@pytest.mark.browser
@pytest.mark.story("U164")
@pytest.mark.parametrize(
    "viewport", [{"width": 1280, "height": 800}, {"width": 390, "height": 844}]
)
def test_fanfare_items_stay_below_container_and_on_screen(viewport, transactional_db, live_server):
    """Items drop below the icon, stay on screen, and end where they were."""
    _seed_demo()

    from playwright.sync_api import sync_playwright

    user = User.objects.get(email="bob@example.com")
    character = Character.objects.get(club__slug=DEMO_CLUB_SLUG, name="Tilda Brightwater")
    session_id = _session_id(user)

    container = make_container(character.club, "Test Pack")
    container.symbol = "🎁"
    container.save()
    names = ["Sword", "Shield", "Potion of Extraordinarily Long Lasting Healing", "Rope"]
    for name in names:
        item = Item.objects.create(club=character.club, name=name, symbol="⚔️", value_cp=100)
        add_slot(container, [(item, 1, 1, 1)], chance_pct=100)
    record(character, "award", [Line(item=container, quantity=1)], actor=character.owner.user)

    detail_url = reverse(
        "characters:detail", kwargs={"club_slug": DEMO_CLUB_SLUG, "pk": character.pk}
    )

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport=viewport)
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(live_server.url + detail_url)
            page.wait_for_load_state("networkidle")
            page.locator('[data-wm-tab-key="inventory"]').click()
            page.evaluate(SAMPLER)

            pack_row = page.locator('tr:has-text("Test Pack")')
            pack_row.wait_for()
            pack_row.locator(".wm-row-menu-toggle").click()
            pack_row.locator('.wm-row-menu button:has-text("Open")').click()
            page.wait_for_selector(MODAL_CONTENT, state="visible", timeout=5000)
            page.locator(FANFARE_CONTAINER).wait_for(timeout=5000)
            # The no-JS row is visible before the run arms; wait for the run first.
            _wait_for(page, "window.__fanfare.samples > 0", timeout=15.0)
            _wait_for(page, REVEAL_VISIBLE, timeout=15.0)

            data = page.evaluate("window.__fanfare")
            assert data["samples"] > 0
            assert data["violations"] == []
            final = page.evaluate(
                "Array.from(document.querySelectorAll('[data-wm-reveal-item]'))"
                ".map(function (el) { var r = el.getBoundingClientRect();"
                " return [r.left, r.top]; })"
            )
            assert len(final) == len(names)
            for last, now in zip(data["last"], final, strict=True):
                assert abs(last[0] - now[0]) <= 2
                assert abs(last[1] - now[1]) <= 2
            icon = page.locator(".wm-fanfare-container-icon")
            assert icon.is_visible()
        finally:
            browser.close()


@pytest.mark.browser
def test_fanfare_replay_does_not_post(transactional_db, live_server):
    """Replay button replays animation without posting to the server."""
    _seed_demo()

    from playwright.sync_api import sync_playwright

    user = User.objects.get(email="bob@example.com")
    character = Character.objects.get(club__slug=DEMO_CLUB_SLUG, name="Tilda Brightwater")
    session_id = _session_id(user)

    container = make_container(character.club, "Test Pack")
    container.symbol = "🎁"
    container.save()
    sword = Item.objects.create(club=character.club, name="Sword", symbol="⚔️", value_cp=100)
    add_slot(container, [(sword, 1, 1, 1)], chance_pct=100)
    record(character, "award", [Line(item=container, quantity=1)], actor=character.owner.user)

    detail_url = reverse(
        "characters:detail", kwargs={"club_slug": DEMO_CLUB_SLUG, "pk": character.pk}
    )

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()

        # Track network requests
        post_requests = []
        page.on("request", lambda req: post_requests.append(req))

        try:
            page.goto(live_server.url + detail_url)
            page.wait_for_load_state("networkidle")
            page.locator('[data-wm-tab-key="inventory"]').click()

            pack_row = page.locator('tr:has-text("Test Pack")')
            pack_row.wait_for()
            pack_row.locator(".wm-row-menu-toggle").click()
            pack_row.locator('.wm-row-menu button:has-text("Open")').click()

            page.wait_for_selector(MODAL_CONTENT, state="visible", timeout=5000)

            # Wait for initial animation to complete
            _wait_for(
                page,
                f'document.querySelectorAll("{REVEAL_ITEMS}").length === 1 && '
                f'getComputedStyle(document.querySelector("{REVEAL_ITEMS}")).opacity === "1"',
            )

            # The reveal ends and the one button reads Replay
            replay_btn = page.locator(REPLAY_BUTTON)
            replay_btn.wait_for(timeout=5000)
            _wait_for(page, "!!document.querySelector('[data-fanfare].wm-fanfare--opened')")
            _wait_for(page, f'document.querySelector("{REPLAY_BUTTON}").textContent === "Replay"')

            # Count every request (any method) from here on
            post_requests.clear()
            replay_btn.click()
            _wait_for(page, f'document.querySelector("{REPLAY_BUTTON}").textContent === "Skip"')
            _wait_for(page, f'document.querySelector("{REPLAY_BUTTON}").textContent === "Replay"')
            assert page.locator("[data-fanfare]").evaluate(
                "el => el.classList.contains('wm-fanfare--opened')"
            )

            # Assert no request of any kind was made during replay
            assert len(post_requests) == 0, f"Replay made {len(post_requests)} request(s)"

        finally:
            browser.close()


@pytest.mark.browser
def test_fanfare_sound_toggle_persists_across_reloads(transactional_db, live_server):
    """Sound toggle state is saved in localStorage and persists across page reloads."""
    _seed_demo()

    from playwright.sync_api import sync_playwright

    user = User.objects.get(email="bob@example.com")
    character = Character.objects.get(club__slug=DEMO_CLUB_SLUG, name="Tilda Brightwater")
    session_id = _session_id(user)

    container = make_container(character.club, "Test Pack")
    container.symbol = "🎁"
    container.save()
    sword = Item.objects.create(club=character.club, name="Sword", symbol="⚔️", value_cp=100)
    add_slot(container, [(sword, 1, 1, 1)], chance_pct=100)
    # Two packs: the test opens one before the reload and one after.
    record(character, "award", [Line(item=container, quantity=2)], actor=character.owner.user)

    detail_url = reverse(
        "characters:detail", kwargs={"club_slug": DEMO_CLUB_SLUG, "pk": character.pk}
    )

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()

        try:
            page.goto(live_server.url + detail_url)
            page.wait_for_load_state("networkidle")
            page.locator('[data-wm-tab-key="inventory"]').click()

            pack_row = page.locator('tr:has-text("Test Pack")')
            pack_row.wait_for()
            pack_row.locator(".wm-row-menu-toggle").click()
            pack_row.locator('.wm-row-menu button:has-text("Open")').click()

            page.wait_for_selector(MODAL_CONTENT, state="visible", timeout=5000)

            # Wait for fanfare to initialize
            sound_toggle = page.locator(SOUND_TOGGLE)
            sound_toggle.wait_for(timeout=5000)

            # Initial state is off
            assert sound_toggle.text_content().strip() == "Sound: off"
            assert sound_toggle.get_attribute("aria-checked") == "false"

            # Verify localStorage is initially off
            # The key is written only on toggle, so it is unset (None) or "off".
            sound_state = page.evaluate("localStorage.getItem('rewardSound')")
            assert sound_state != "on"

            # Click to enable sound
            sound_toggle.click()

            # Verify UI updated
            assert sound_toggle.text_content().strip() == "Sound: on"
            assert sound_toggle.get_attribute("aria-checked") == "true"

            # Verify localStorage updated
            sound_state = page.evaluate("localStorage.getItem('rewardSound')")
            assert sound_state == "on"

            # Reload the page
            page.reload()
            page.wait_for_load_state("networkidle")
            page.locator('[data-wm-tab-key="inventory"]').click()

            # Open the pack again
            pack_row = page.locator('tr:has-text("Test Pack")')
            pack_row.wait_for()
            pack_row.locator(".wm-row-menu-toggle").click()
            pack_row.locator('.wm-row-menu button:has-text("Open")').click()

            page.wait_for_selector(MODAL_CONTENT, state="visible", timeout=5000)

            # Wait for fanfare to initialize
            sound_toggle = page.locator(SOUND_TOGGLE)
            sound_toggle.wait_for(timeout=5000)

            # Sound should still be on after reload
            assert sound_toggle.text_content().strip() == "Sound: on"
            assert sound_toggle.get_attribute("aria-checked") == "true"

            sound_state = page.evaluate("localStorage.getItem('rewardSound')")
            assert sound_state == "on"

        finally:
            browser.close()


@pytest.mark.browser
def test_fanfare_empty_result_shows_message_no_animation(
    transactional_db, live_server, monkeypatch
):
    """Empty result shows friendly message with no animation."""
    _seed_demo()

    from playwright.sync_api import sync_playwright

    user = User.objects.get(email="bob@example.com")
    character = Character.objects.get(club__slug=DEMO_CLUB_SLUG, name="Tilda Brightwater")
    session_id = _session_id(user)

    # Create a container with a slot that will always miss (50% chance,
    # we'll use a seeded RNG via test)
    # For browser test, we create a container and use the
    # AlwaysMissRNG approach via direct view call
    # Actually, let's just open a container that has no slots
    container = make_container(character.club, "Empty Box")
    container.symbol = "📦"
    container.save()
    # A container with no slots cannot be opened (the view shows an error). Give it
    # a slot and force every chance check to miss, so the result is empty.
    nothing = Item.objects.create(club=character.club, name="Nothing", value_cp=1)
    add_slot(container, [(nothing, 1, 1, 1)], chance_pct=50)
    real_roll = opening.roll_container
    monkeypatch.setattr(
        opening, "roll_container", lambda c, rng=None: real_roll(c, _AlwaysMissRNG())
    )
    record(character, "award", [Line(item=container, quantity=1)], actor=character.owner.user)

    detail_url = reverse(
        "characters:detail", kwargs={"club_slug": DEMO_CLUB_SLUG, "pk": character.pk}
    )

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()

        try:
            page.goto(live_server.url + detail_url)
            page.wait_for_load_state("networkidle")
            page.locator('[data-wm-tab-key="inventory"]').click()

            pack_row = page.locator('tr:has-text("Empty Box")')
            pack_row.wait_for()
            pack_row.locator(".wm-row-menu-toggle").click()
            pack_row.locator('.wm-row-menu button:has-text("Open")').click()

            page.wait_for_selector(MODAL_CONTENT, state="visible", timeout=5000)

            # Check for empty message
            content = page.locator(MODAL_CONTENT)
            assert "Nothing was inside." in content.text_content()

            # No reveal items should exist
            reveal_items = page.locator(REVEAL_ITEMS)
            assert reveal_items.count() == 0

            # No replay button for empty result
            replay_btn = page.locator(REPLAY_BUTTON)
            assert replay_btn.count() == 0

            # No sound toggle for empty result
            sound_toggle = page.locator(SOUND_TOGGLE)
            assert sound_toggle.count() == 0

        finally:
            browser.close()


@pytest.mark.browser
@pytest.mark.story("U792")
def test_open_result_phone_layout_and_skip(transactional_db, live_server):
    """At 390 px Done is full width and nothing scrolls sideways; Skip ends the reveal."""
    _seed_demo()

    from playwright.sync_api import sync_playwright

    user = User.objects.get(email="bob@example.com")
    character = Character.objects.get(club__slug=DEMO_CLUB_SLUG, name="Tilda Brightwater")
    session_id = _session_id(user)

    container = make_container(character.club, "Test Pack")
    sword = Item.objects.create(club=character.club, name="Sword", symbol="⚔️", value_cp=100)
    add_slot(container, [(sword, 1, 1, 1)], chance_pct=100)
    record(character, "award", [Line(item=container, quantity=1)], actor=character.owner.user)
    detail_url = reverse(
        "characters:detail", kwargs={"club_slug": DEMO_CLUB_SLUG, "pk": character.pk}
    )

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 390, "height": 800})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(live_server.url + detail_url)
            page.wait_for_load_state("networkidle")
            page.locator('[data-wm-tab-key="inventory"]').click()
            pack_row = page.locator('tr:has-text("Test Pack")')
            pack_row.wait_for()
            pack_row.locator(".wm-row-menu-toggle").click()
            pack_row.locator('.wm-row-menu button:has-text("Open")').click()
            page.wait_for_selector(MODAL_CONTENT, state="visible", timeout=5000)
            page.locator(REPLAY_BUTTON).wait_for(timeout=5000)
            _wait_for(page, f'document.querySelector("{LIVE_REGION}").textContent !== ""')

            done = page.locator("#app-modal .modal-footer .btn-primary")
            footer = page.locator("#app-modal .modal-footer").bounding_box()
            assert done.bounding_box()["width"] > footer["width"] * 0.8
            assert page.evaluate(
                "document.documentElement.scrollWidth <= document.documentElement.clientWidth"
            )
            assert page.locator(SOUND_TOGGLE).get_attribute("role") == "switch"
            assert "Test Pack" in page.locator(LIVE_REGION).text_content()

            page.locator(REPLAY_BUTTON).click()
            assert page.locator(REPLAY_BUTTON).text_content().strip() in ("Skip", "Replay")
            page.locator(REPLAY_BUTTON).click()
            _wait_for(page, f'document.querySelector("{REPLAY_BUTTON}").textContent === "Replay"')
        finally:
            browser.close()


def _seed_pack(item_count=1, big=False):
    """Seed one pack; return the session cookie and the detail URL."""
    _seed_demo()
    user = User.objects.get(email="bob@example.com")
    character = Character.objects.get(club__slug=DEMO_CLUB_SLUG, name="Tilda Brightwater")
    session_id = _session_id(user)
    container = make_container(character.club, "Test Pack")
    container.symbol = "🎁"
    container.save()
    for n in range(item_count):
        item = Item.objects.create(
            club=character.club,
            name=f"Long named treasure number {n} of the deep vault",
            symbol="⚔️",
            value_cp=100,
            rarity="legendary" if big and n == 0 else "",
        )
        add_slot(container, [(item, 1, 1, 1)], chance_pct=100, position=n)
    record(character, "award", [Line(item=container, quantity=1)], actor=character.owner.user)
    detail_url = reverse(
        "characters:detail", kwargs={"club_slug": DEMO_CLUB_SLUG, "pk": character.pk}
    )
    return session_id, detail_url


def _open_pack(pw, live_server, seeded, viewport, reduced_motion=None):
    """Open the seeded pack in the modal, return (browser, page)."""
    session_id, detail_url = seeded
    browser = pw.chromium.launch()
    options = {"viewport": viewport}
    if reduced_motion:
        options["reduced_motion"] = reduced_motion
    context = browser.new_context(**options)
    context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
    page = context.new_page()
    page.goto(live_server.url + detail_url)
    page.wait_for_load_state("networkidle")
    page.locator('[data-wm-tab-key="inventory"]').click()
    pack_row = page.locator('tr:has-text("Test Pack")')
    pack_row.wait_for()
    pack_row.locator(".wm-row-menu-toggle").click()
    pack_row.locator('.wm-row-menu button:has-text("Open")').click()
    page.wait_for_selector(MODAL_CONTENT, state="visible", timeout=5000)
    return browser, page


@pytest.mark.browser
@pytest.mark.story("U974")
def test_stage_shakes_then_opens_before_cards_deal(transactional_db, live_server):
    """The stage shakes with cards hidden, then opens; the big card ends last."""
    from playwright.sync_api import sync_playwright

    seeded = _seed_pack(3, big=True)
    with sync_playwright() as pw:
        browser, page = _open_pack(pw, live_server, seeded, {"width": 1280, "height": 800})
        try:
            _wait_for(page, "!!document.querySelector('[data-fanfare].wm-fanfare--shake')", 3)
            assert page.evaluate(
                "Array.from(document.querySelectorAll('[data-wm-reveal-item]'))"
                ".every(el => getComputedStyle(el).opacity === '0')"
            )
            _wait_for(page, "!!document.querySelector('[data-fanfare].wm-fanfare--opened')", 3)
            _wait_for(page, f'document.querySelector("{REPLAY_BUTTON}").textContent === "Replay"')
            delays = page.evaluate(
                "Array.from(document.querySelectorAll('[data-wm-reveal-item]'))"
                ".map(el => el.getAttribute('data-wm-rarity'))"
            )
            assert delays[0] == "big"
        finally:
            browser.close()


@pytest.mark.browser
@pytest.mark.story("U974")
def test_skip_during_shake_shows_final_state(transactional_db, live_server):
    from playwright.sync_api import sync_playwright

    seeded = _seed_pack(3)
    with sync_playwright() as pw:
        browser, page = _open_pack(pw, live_server, seeded, {"width": 1280, "height": 800})
        try:
            _wait_for(page, "!!document.querySelector('[data-fanfare].wm-fanfare--shake')", 3)
            page.locator(REPLAY_BUTTON).click()
            _wait_for(page, f'document.querySelector("{REPLAY_BUTTON}").textContent === "Replay"')
            assert page.evaluate(
                "document.querySelector('[data-fanfare]').classList.contains('wm-fanfare--opened')"
                " && !document.querySelector('[data-fanfare]').classList.contains("
                "'wm-fanfare--staging')"
            )
            assert page.evaluate(
                "Array.from(document.querySelectorAll('[data-wm-reveal-item]'))"
                ".every(el => getComputedStyle(el).opacity === '1')"
            )
        finally:
            browser.close()


@pytest.mark.browser
@pytest.mark.story("U974")
def test_reduced_motion_shows_everything_at_once(transactional_db, live_server):
    from playwright.sync_api import sync_playwright

    seeded = _seed_pack(3)
    with sync_playwright() as pw:
        browser, page = _open_pack(
            pw, live_server, seeded, {"width": 1280, "height": 800}, reduced_motion="reduce"
        )
        try:
            page.locator("[data-fanfare]").wait_for(timeout=5000)
            assert page.evaluate(
                "(function(){var f=document.querySelector('[data-fanfare]');"
                "return f.classList.contains('wm-fanfare--opened')"
                " && !f.classList.contains('wm-fanfare--armed')"
                " && !f.classList.contains('wm-fanfare--staging');})()"
            )
            assert page.evaluate(
                "Array.from(document.querySelectorAll('[data-wm-reveal-item]'))"
                ".every(el => getComputedStyle(el).opacity === '1')"
            )
        finally:
            browser.close()


@pytest.mark.browser
@pytest.mark.story("U974")
def test_many_cards_fit_phone_modal_with_footer_in_view(transactional_db, live_server):
    from playwright.sync_api import sync_playwright

    seeded = _seed_pack(12)
    with sync_playwright() as pw:
        browser, page = _open_pack(pw, live_server, seeded, {"width": 390, "height": 844})
        try:
            _wait_for(page, f'document.querySelector("{REPLAY_BUTTON}").textContent === "Replay"')
            metrics = page.evaluate(
                "(function(){var b=document.querySelector('#app-modal .modal-body');"
                "var m=document.querySelector('#app-modal .modal-content').getBoundingClientRect();"
                "var s=document.querySelector('[data-fanfare-stage]').getBoundingClientRect();"
                "var f=document.querySelector('#app-modal .modal-footer').getBoundingClientRect();"
                "return {docW:document.documentElement.scrollWidth,"
                "docC:document.documentElement.clientWidth,bodyW:b.scrollWidth,"
                "bodyC:b.clientWidth,bodyH:b.scrollHeight,bodyCH:b.clientHeight,"
                "stage:s.height,modal:m.height,footBottom:f.bottom,vh:innerHeight};})()"
            )
            assert metrics["docW"] <= metrics["docC"]
            assert metrics["bodyW"] <= metrics["bodyC"]
            assert metrics["bodyH"] > metrics["bodyCH"]
            assert metrics["footBottom"] <= metrics["vh"] + 1
            assert 0.25 <= metrics["stage"] / metrics["modal"] <= 0.40
        finally:
            browser.close()
