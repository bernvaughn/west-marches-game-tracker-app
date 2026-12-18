"""Bottom bar on phones (U553).

The bar renders on signed-in club pages, below 768 px in CSS. These unit
tests check the markup the server sends: the five items in order, the allow
list (no Stats), feature gating, active states, and the More button.
"""

import time

import pytest
from django.test import Client
from django.urls import reverse
from playwright.sync_api import sync_playwright


def _wait_for(page, expression, timeout=5.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if page.evaluate(expression):
            return
        page.wait_for_timeout(50)
    raise AssertionError(f"Timed out waiting for: {expression}")


pytestmark = [pytest.mark.django_db, pytest.mark.story("U553")]

BAR_ITEMS = (
    ("Home", "accounts:player_dashboard"),
    ("Character", "characters:mine"),
    ("Town", "shops:index"),
    ("Sessions", "play_sessions:calendar"),
)


def home(login, user, club):
    return login(user).get(reverse("club_home", args=[club.slug]), follow=True).content.decode()


def bar(body):
    """Return the bottom bar slice of a rendered page."""
    start = body.index('<nav class="wm-bottom-bar no-print d-print-none" aria-label="Bottom bar">')
    return body[start : body.index("</nav>", start)]


def bar_labels(body):
    """Label texts of the bar items, in document order."""
    labels = []
    idx = 0
    while True:
        start = body.find('class="wm-bottom-bar-label"', idx)
        if start == -1:
            return labels
        end = body.index(">", start)
        close = body.index("</span>", end)
        labels.append(body[end + 1 : close])
        idx = close


def test_bar_shows_five_items_in_order(login, club, player):
    body = home(login, player, club)
    assert (
        body.count('<nav class="wm-bottom-bar no-print d-print-none" aria-label="Bottom bar">') == 1
    )
    assert bar_labels(body) == [label for label, _url in BAR_ITEMS] + ["More"]
    b = bar(body)
    for label, url_name in BAR_ITEMS:
        assert f'href="{reverse(url_name, args=[club.slug])}"' in b, label
    assert "Stats" not in bar_labels(body)
    assert reverse("characters:stats", args=[club.slug]) not in b


def test_more_button_opens_side_menu(login, club, player):
    body = home(login, player, club)
    b = bar(body)
    assert '<button type="button" class="wm-bottom-bar-link"' in b
    assert 'data-bs-target="#site-menu"' in b
    assert 'aria-controls="site-menu"' in b


def test_turned_off_feature_drops_item(login, club, player, club_features_off):
    club_features_off(club, "shops", "quests", "downtime", "map", "graveyard", "goals")
    body = home(login, player, club)
    b = bar(body)
    assert bar_labels(body) == ["Home", "Character", "Sessions", "More"]
    assert reverse("shops:index", args=[club.slug]) not in b
    assert reverse("characters:mine", args=[club.slug]) in b
    assert reverse("play_sessions:calendar", args=[club.slug]) in b


def test_dashboard_marks_home_active(login, club, player):
    body = home(login, player, club)
    b = bar(body)
    href = 'href="{}"'.format(reverse("accounts:player_dashboard", args=[club.slug]))
    a_start = b.index("<a ", b.index(href) - 60)
    chunk = b[a_start : a_start + 120]
    assert 'aria-current="page"' in chunk
    assert 'class="wm-bottom-bar-link active"' in chunk


def test_town_page_marks_town_active(login, club, player):
    body = login(player).get(reverse("shops:index", args=[club.slug]), follow=True).content.decode()
    b = bar(body)
    href = 'href="{}"'.format(reverse("shops:index", args=[club.slug]))
    start = b.index(href)
    assert 'aria-current="page"' in b[start : start + 120]


def test_bar_outside_menu_and_after_main(login, club, player):
    body = home(login, player, club)
    bar_start = body.index(
        '<nav class="wm-bottom-bar no-print d-print-none" aria-label="Bottom bar">'
    )
    assert body.index("</main>") < bar_start
    assert body.index('id="site-menu"') < bar_start
    # Not inside the offcanvas: the menu ends before the bar begins.
    menu_end = body.index("wm-menu-logout", body.index('id="site-menu"'))
    assert menu_end < bar_start


def test_no_bar_for_anonymous(club):
    body = Client().get(reverse("club_home", args=[club.slug])).content.decode()
    assert "wm-bottom-bar" not in body


def test_no_bar_on_club_less_site_home(login, player):
    body = login(player).get(reverse("home")).content.decode()
    assert "wm-bottom-bar" not in body


@pytest.mark.browser
@pytest.mark.story("U683")
@pytest.mark.parametrize("color_scheme", ["light", "dark"])
@pytest.mark.django_db(transaction=True)
def test_more_tab_computed_style_matches_home(login, club, player, live_server, color_scheme):
    """At 390 px, the More tab's computed style matches a non-active Home link in light and dark."""
    # Use Playwright to inspect computed styles

    # Get the session cookie for login
    client = login(player)
    session_id = client.cookies["sessionid"].value

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(
            viewport={"width": 390, "height": 844}, color_scheme=color_scheme
        )
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            # Navigate to the club home page (URL is /c/<club_slug>/)
            page.goto(f"{live_server.url}/c/{club.slug}/", wait_until="networkidle")

            # Wait for the page to load
            page.wait_for_load_state("networkidle")

            # Verify theme took effect
            theme = page.evaluate("() => document.documentElement.dataset.bsTheme")
            assert theme == color_scheme

            # Get the More button element
            more_button = page.locator(".wm-bottom-bar button.wm-bottom-bar-link")
            # Use the Character link (second link, index 1) which is NOT active on club_home
            non_active_link = page.locator(".wm-bottom-bar a.wm-bottom-bar-link").nth(1)

            # Get computed styles using window.getComputedStyle
            more_bg = more_button.evaluate("el => window.getComputedStyle(el).backgroundColor")
            link_bg = non_active_link.evaluate("el => window.getComputedStyle(el).backgroundColor")
            more_border = more_button.evaluate("el => window.getComputedStyle(el).borderTopWidth")
            link_border = non_active_link.evaluate(
                "el => window.getComputedStyle(el).borderTopWidth"
            )
            more_color = more_button.evaluate("el => window.getComputedStyle(el).color")
            link_color = non_active_link.evaluate("el => window.getComputedStyle(el).color")
            more_font_size = more_button.evaluate("el => window.getComputedStyle(el).fontSize")
            link_font_size = non_active_link.evaluate("el => window.getComputedStyle(el).fontSize")
            more_height = more_button.evaluate("el => el.clientHeight")

            # Assertions
            # More button should have transparent background (rgba(0, 0, 0, 0) or transparent)
            assert more_bg in ("rgba(0, 0, 0, 0)", "transparent")
            assert link_bg == more_bg  # same background color
            assert more_border == "0px" and link_border == "0px"  # both have no border
            assert more_color == link_color  # same text color
            assert more_font_size == link_font_size  # same font size
            assert more_height >= 44  # tap target >= 44px
        finally:
            browser.close()
