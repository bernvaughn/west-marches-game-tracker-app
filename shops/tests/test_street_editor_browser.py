"""Browser regression test for the Street editor gap controls.

Covers:
- Clicking plus/minus updates the grid blank count immediately.
- Icons render (the <use> href points at the real bootstrap-icons sprite).
- Keyboard focus stays on the pressed button.
- Shop names with apostrophes render correctly in aria-labels.
- After Save + reload, the editor grid matches the player street at 390px.
- Drag reorders shops and gap panel rows stay in sync with the grid.
"""

import time

import pytest
from django.core.management import call_command
from django.test import Client

from accounts.models import User

pytestmark = [pytest.mark.browser]


def _session_id(user):
    """Log in server-side and return the session cookie for Playwright."""
    client = Client()
    client.force_login(user)
    return client.cookies["sessionid"].value


def _clear_places(club):
    """Delete the demo shops, quests, downtime actions and club goals so only our shops remain.

    Town fixtures come back on every editor GET, after the last shop.
    """
    from django.db.models.query import QuerySet

    from downtime.models import DowntimeAction
    from goals.models import ClubGoal, GoalGift, GoalGiftItem
    from quests.models import Quest
    from shops.models import Shop, TownFixture

    Shop.objects.filter(club=club).delete()
    # Goal gifts are append-only; the plain QuerySet.delete skips that guard for test setup.
    QuerySet.delete(GoalGiftItem.objects.filter(gift__goal__club=club))
    QuerySet.delete(GoalGift.objects.filter(goal__club=club))
    ClubGoal.objects.filter(club=club).delete()
    Quest.objects.filter(club=club).delete()
    DowntimeAction.objects.filter(club=club).delete()
    TownFixture.objects.filter(club=club).delete()


def _wait_for(page, expression, timeout=5.0):
    # The app CSP has no unsafe-eval, so page.wait_for_function cannot run.
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if page.evaluate(expression):
            return
        page.wait_for_timeout(50)
    raise AssertionError(f"Timed out waiting for: {expression}")


@pytest.mark.browser
@pytest.mark.story("U243")
@pytest.mark.parametrize("width", [1280, 390])
def test_street_editor_gap_controls(transactional_db, live_server, width):
    """Plus/minus buttons update the grid, keep focus, show icons, and save."""
    call_command("seed_demo", verbosity=0)

    from playwright.sync_api import sync_playwright

    from shops.models import Shop

    user = User.objects.get(email="gm@example.com")
    session_id = _session_id(user)

    club = user.memberships.filter(is_club_admin=True).first().club

    # Remove demo-created shops so we start with exactly 3 shops.
    _clear_places(club)

    # Create 3 shops with non-uniform gaps: A=0, B=1, C=1 (positions 0, 2, 4).
    a = Shop.objects.create(club=club, name="Alpha", street_position=0)
    b = Shop.objects.create(club=club, name="Bravo", street_position=2)
    c = Shop.objects.create(club=club, name="Charlie", street_position=4)

    from shops.models import Rotation

    rot = Rotation.objects.create(club=club, name="Always", open_date="2000-01-01")
    rot.shops.add(a, b, c)

    # Set max_gap=3 so plus on a gap-1 row stays enabled and keeps focus.
    club.street_max_gap = 3
    club.save()

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": width, "height": 800})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            # Go to the street editor for the demo club.
            page.goto(f"{live_server.url}/c/demo/shops/manage/street-editor/")
            page.wait_for_load_state("networkidle")

            # The gap panel should have plus/minus buttons with icons.
            minus = page.locator(".wm-gap-minus").first
            plus = page.locator(".wm-gap-plus").first

            # Icons should use the real bootstrap-icons sprite.
            minus_href = minus.locator("svg use").get_attribute("href")
            assert "bootstrap-icons" in minus_href and minus_href.endswith("#dash-lg"), (
                f"Minus icon href should use bootstrap-icons sprite: {minus_href}"
            )
            plus_href = plus.locator("svg use").get_attribute("href")
            assert "bootstrap-icons" in plus_href and plus_href.endswith("#plus-lg"), (
                f"Plus icon href should use bootstrap-icons sprite: {plus_href}"
            )

            # Test focus with mid-range gap (Bravo starts at gap 1, max_gap=3).
            # Select the Bravo row's plus button.
            bravo_row = page.locator(".wm-gap-row:has-text('Bravo')")
            bravo_plus = bravo_row.locator(".wm-gap-plus")
            bravo_minus = bravo_row.locator(".wm-gap-minus")
            bravo_count = bravo_row.locator(".wm-gap-count")

            # Click plus on Bravo (gap 1 -> 2). Plus stays enabled (max is 3).
            bravo_plus.click()
            page.wait_for_timeout(200)
            assert bravo_count.text_content() == "2"
            assert not bravo_plus.is_disabled()
            _wait_for(page, "document.activeElement.classList.contains('wm-gap-plus')")

            # Click minus on Bravo (gap 2 -> 1). Minus stays enabled.
            bravo_minus.click()
            page.wait_for_timeout(200)
            assert bravo_count.text_content() == "1"
            assert not bravo_minus.is_disabled()
            assert not bravo_plus.is_disabled()
            _wait_for(page, "document.activeElement.classList.contains('wm-gap-minus')")

            # Click plus again (gap 1 -> 2) to set gap to 2 before saving.
            bravo_plus.click()
            page.wait_for_timeout(200)
            assert bravo_count.text_content() == "2"

            # Icons should use the real bootstrap-icons sprite.
            minus_href = minus.locator("svg use").get_attribute("href")
            assert "bootstrap-icons" in minus_href and minus_href.endswith("#dash-lg"), (
                f"Minus icon href should use bootstrap-icons sprite: {minus_href}"
            )
            plus_href = plus.locator("svg use").get_attribute("href")
            assert "bootstrap-icons" in plus_href and plus_href.endswith("#plus-lg"), (
                f"Plus icon href should use bootstrap-icons sprite: {plus_href}"
            )

            # Save the layout.
            page.get_by_role("button", name="Save street layout").click()
            page.wait_for_load_state("networkidle")

            # Reload and check the grid still shows the saved gaps.
            page.reload()
            page.wait_for_load_state("networkidle")
            assert bravo_count.text_content() == "2"

            # Common function: blank counts before each open shop lot.
            # Works on both editor grid and player street (class names only).
            blank_counts = page.evaluate(
                """() => {
                    const grid = document.querySelector("#street-editor-grid");
                    const lots = Array.from(grid.querySelectorAll(".wm-street-lot"));
                    const blanks = [];
                    let count = 0;
                    let inShopRun = false;
                    for (const lot of lots) {
                        const isShop = lot.dataset.lot === 'place'
                            || lot.querySelector(".wm-street-name");
                        const isFiller = lot.classList.contains("wm-street-lot--filler");
                        const isStall = lot.classList.contains("wm-street-lot--stall");
                        if (isShop) {
                            blanks.push(count);
                            count = 0;
                            inShopRun = true;
                        } else if (isStall) {
                            break;
                        } else if (isFiller && inShopRun) {
                            count++;
                        }
                    }
                    return blanks;
                }"""
            )

            # Navigate to the player street (not the demo landing page).
            page.goto(f"{live_server.url}/c/demo/shops/")
            page.wait_for_load_state("networkidle")

            player_blanks = page.evaluate(
                """() => {
                    const lots = Array.from(document.querySelectorAll(".wm-street-lot"));
                    const blanks = [];
                    let count = 0;
                    let inShopRun = false;
                    for (const lot of lots) {
                        const isFiller = lot.classList.contains("wm-street-lot--filler");
                        const isStall = lot.classList.contains("wm-street-lot--stall");
                        const isShop = !isStall && lot.querySelector(".wm-street-name");
                        if (isShop) {
                            blanks.push(count);
                            count = 0;
                            inShopRun = true;
                        } else if (isStall) {
                            break;
                        } else if (isFiller && inShopRun) {
                            count++;
                        }
                    }
                    return blanks;
                }"""
            )

            # After save: Alpha 0, Bravo 2, Charlie 1, then the two fixtures with 0.
            assert blank_counts == [0, 2, 1, 0, 0], (
                f"Editor blanks should be [0, 2, 1, 0, 0]: {blank_counts}"
            )
            assert player_blanks == [0, 2, 1, 0, 0], (
                f"Player street blanks should be [0, 2, 1, 0, 0]: {player_blanks}"
            )
        finally:
            browser.close()


@pytest.mark.browser
def test_street_editor_apostrophe_name(transactional_db, live_server):
    """Shop names with apostrophes render correctly in aria-labels."""
    call_command("seed_demo", verbosity=0)

    from playwright.sync_api import sync_playwright

    from shops.models import Rotation, Shop

    user = User.objects.get(email="gm@example.com")
    session_id = _session_id(user)

    # Create a shop with an apostrophe/quote name in the demo club.
    club = user.memberships.filter(is_club_admin=True).first().club
    Shop.objects.filter(club=club).delete()
    shop = Shop.objects.create(
        club=club,
        name='Bob\'s "Wares" <b>',
        street_position=0,
    )
    rot = Rotation.objects.create(club=club, name="Always", open_date="2000-01-01")
    rot.shops.add(shop)

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(f"{live_server.url}/c/demo/shops/manage/street-editor/")
            page.wait_for_load_state("networkidle")

            # Check aria-labels contain shop names without escapejs artifacts.
            aria_labels = page.locator(".wm-gap-minus, .wm-gap-plus").evaluate_all(
                "els => els.map(el => el.getAttribute('aria-label'))"
            )
            found = False
            for label in aria_labels:
                if "Bob's" in label and "Wares" in label:
                    found = True
                    # No escapejs artifacts like \' in HTML attribute values
                    msg = "Aria label should not contain escapejs backslash: " + label
                    assert "\\'" not in label, msg
            assert found, "No aria label found for Bob's Wares shop. Labels: " + str(aria_labels)
        finally:
            browser.close()


@pytest.mark.browser
@pytest.mark.story("U243")
@pytest.mark.parametrize("width", [1280, 390])
def test_street_editor_drag_keeps_gaps_in_sync(transactional_db, live_server, width):
    """Drag reorders shops; gap panel rows stay in sync with the grid."""
    call_command("seed_demo", verbosity=0)

    from playwright.sync_api import sync_playwright

    from shops.models import Rotation, Shop

    user = User.objects.get(email="gm@example.com")
    session_id = _session_id(user)

    club = user.memberships.filter(is_club_admin=True).first().club

    # Remove demo-created shops so we start with exactly 3 shops.
    _clear_places(club)

    # Create 3 shops with non-uniform gaps.
    a = Shop.objects.create(club=club, name="Alpha", street_position=0)
    b = Shop.objects.create(club=club, name="Bravo", street_position=2)
    c = Shop.objects.create(club=club, name="Charlie", street_position=5)

    rot = Rotation.objects.create(club=club, name="Always", open_date="2000-01-01")
    rot.shops.add(a, b, c)

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": width, "height": 800})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(f"{live_server.url}/c/demo/shops/manage/street-editor/")
            page.wait_for_load_state("networkidle")

            # Initial state: A has 0 blanks, B has 1 blank, C has 2 blanks
            gap_rows = page.locator('.wm-gap-row[data-place-kind="shop"]')
            assert gap_rows.count() == 3
            counts = gap_rows.locator(".wm-gap-count").all_text_contents()
            assert counts == ["0", "1", "2"], f"Initial counts should be 0,1,2: {counts}"

            # Drag Charlie to first position using drag events.
            charlie_selector = (
                '#street-editor-grid [data-lot="place"][data-place-key="shop:' + str(c.pk) + '"]'
            )
            alpha_selector = (
                '#street-editor-grid [data-lot="place"][data-place-key="shop:' + str(a.pk) + '"]'
            )

            # Dispatch drag events via page.evaluate with a DataTransfer.
            page.evaluate(
                """([charlieSelector, alphaSelector]) => {
                    const charlie = document.querySelector(charlieSelector);
                    const alpha = document.querySelector(alphaSelector);
                    const dt = new DataTransfer();
                    dt.setData('text/plain', charlie.dataset.placeKey);

                    charlie.dispatchEvent(new DragEvent('dragstart', {
                        bubbles: true, cancelable: true, dataTransfer: dt
                    }));
                    alpha.dispatchEvent(new DragEvent('dragover', {
                        bubbles: true, cancelable: true, dataTransfer: dt,
                        clientX: alpha.getBoundingClientRect().left + 10,
                        clientY: alpha.getBoundingClientRect().top + 10
                    }));
                    alpha.dispatchEvent(new DragEvent('drop', {
                        bubbles: true, cancelable: true, dataTransfer: dt
                    }));
                    charlie.dispatchEvent(new DragEvent('dragend', {
                        bubbles: true, cancelable: true, dataTransfer: dt
                    }));
                }""",
                [charlie_selector, alpha_selector],
            )
            page.wait_for_timeout(300)

            # After drag: order is C, A, B. Gaps stay at slots: [0, 1, 2].
            # So C has 0 blanks before it, A has 1, B has 2.
            counts = gap_rows.locator(".wm-gap-count").all_text_contents()
            assert counts == ["0", "1", "2"], (
                f"After drag C,A,B with gaps [0,1,2], counts should be 0,1,2: {counts}"
            )

            # Verify Charlie is before Alpha in the grid, with 1 blank between them.
            result = page.evaluate(
                """([cShopId, aShopId]) => {
                    const grid = document.querySelector("#street-editor-grid");
                    const lots = Array.from(grid.querySelectorAll(".wm-street-lot"));
                    const cIdx = lots.findIndex(l => {
                        return l.dataset.placeKey === 'shop:' + cShopId;
                    });
                    const aIdx = lots.findIndex(l => {
                        return l.dataset.placeKey === 'shop:' + aShopId;
                    });
                    let blanks = 0;
                    for (let i = cIdx + 1; i < aIdx; i++) {
                        if (lots[i].dataset.lot !== 'place') blanks++;
                    }
                    return { cIdx, aIdx, blanks };
                }""",
                [str(c.pk), str(a.pk)],
            )
            assert result["aIdx"] > result["cIdx"], "Charlie should be before Alpha after drag"
            assert result["blanks"] == 1, (
                f"Should have 1 blank between Charlie and Alpha: {result['blanks']}"
            )
        finally:
            browser.close()
