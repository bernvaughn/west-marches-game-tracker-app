"""Bottom bar on phones (U553).

The bar renders on signed-in club pages, below 768 px in CSS. These unit
tests check the markup the server sends: the five items in order, the allow
list (no Stats), feature gating, active states, and the More button.
"""

import time
from types import SimpleNamespace

import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone
from playwright.sync_api import sync_playwright

from accounts import navigation
from accounts.models import Membership
from play_sessions.models import PlaySession
from shops.models import Shop
from tests.browser import open_page, session_cookie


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
    labels: list[str] = []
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


def test_site_admin_without_membership_can_open_home_and_sessions(login, club, site_admin):
    client = login(site_admin)
    response = client.get(reverse("items:index", args=[club.slug]))
    markup = bar(response.content.decode())
    assert bar_labels(markup) == [label for label, _ in BAR_ITEMS] + ["More"]
    for name in ("accounts:player_dashboard", "play_sessions:calendar"):
        url = reverse(name, args=[club.slug])
        assert f'href="{url}"' in markup
        assert client.get(url, follow=True).status_code == 200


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


@pytest.mark.parametrize(
    ("page", "tab"),
    [
        ("characters:detail", "characters:mine"),
        ("characters:edit", "characters:mine"),
        ("characters:classes", "characters:mine"),
        ("characters:handover", "characters:mine"),
        ("characters:adjust", "characters:mine"),
        ("characters:consume", "characters:mine"),
        ("characters:print_items", "characters:mine"),
        ("characters:print_session_pack", "characters:mine"),
        ("character_build:abilities", "characters:mine"),
        ("character_build:abilities_history", "characters:mine"),
        ("character_build:choices", "characters:mine"),
        ("character_build:choices_history", "characters:mine"),
        *[
            pytest.param(name, "characters:mine", marks=pytest.mark.story("U937"))
            for name in (
                "character_build:choices_deck",
                "character_build:choices_card",
                "character_build:choices_pick",
                "character_build:choices_done",
            )
        ],
        ("character_build:hit_points", "characters:mine"),
        ("character_build:hit_points_history", "characters:mine"),
        ("ledger:character_history", "characters:mine"),
        ("spells:choose", "characters:mine"),
        ("spells:history", "characters:mine"),
        ("play_tracker:list", "characters:mine"),
        ("play_tracker:play_copy", "characters:mine"),
        ("play_tracker:table_sheet", "characters:mine"),
        ("achievements_year:detail", "characters:mine"),
        ("achievements:give", "characters:mine"),
        ("shops:detail", "shops:index"),
        ("shops:player_shop", "shops:index"),
        ("shops:sell_junk_pick", "shops:index"),
        ("play_sessions:session_detail", "play_sessions:calendar"),
        ("play_sessions:session_edit", "play_sessions:calendar"),
        ("play_sessions:attendance", "play_sessions:calendar"),
        ("play_sessions:wrapup", "play_sessions:calendar"),
        ("play_sessions:recap_edit", "play_sessions:calendar"),
    ],
)
def test_subpage_marks_its_bottom_bar_tab(rf, club, player, page, tab):
    request = rf.get("/")
    request.club = club
    request.user = player
    request.membership = Membership.objects.get(club=club, user=player)
    request.resolver_match = SimpleNamespace(view_name=page)
    bar_urls = {url for _, url in BAR_ITEMS}
    active = [
        link.url_name
        for link in navigation.entries_for(request)["primary"]
        if link.url_name in bar_urls and link.active
    ]
    assert active == [tab]


def assert_active_tab(response, club, tab):
    assert response.status_code == 200
    markup = bar(response.content.decode())
    href = reverse(tab, args=[club.slug])
    assert f'class="wm-bottom-bar-link active" href="{href}" aria-current="page"' in markup
    assert markup.count('aria-current="page"') == 1


def test_character_tab_stays_active_after_redirect_to_sheet(login, club, player, character):
    response = login(player).get(reverse("characters:mine", args=[club.slug]), follow=True)
    assert response.resolver_match.view_name == "characters:detail"
    assert response.request["PATH_INFO"] == reverse(
        "characters:detail", args=[club.slug, character.pk]
    )
    assert_active_tab(response, club, "characters:mine")


def test_shop_detail_marks_town_active(login, club, club_admin):
    shop = Shop.objects.create(club=club, name="Blacksmith")
    response = login(club_admin).get(reverse("shops:detail", args=[club.slug, shop.pk]))
    assert_active_tab(response, club, "shops:index")


def test_session_detail_marks_sessions_active(login, club, player):
    session = PlaySession.objects.create(club=club, title="Expedition", starts_at=timezone.now())
    response = login(player).get(
        reverse("play_sessions:session_detail", args=[club.slug, session.pk])
    )
    assert_active_tab(response, club, "play_sessions:calendar")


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
@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    ("role", "count"),
    [
        ("site_admin", 5),
        ("club_admin", 5),
        ("game_master", 5),
        ("player", 5),
        ("player", 4),
        ("player", 3),
    ],
)
def test_bottom_bar_fills_phone_width(request, club, live_server, role, count):
    session = session_cookie(request.getfixturevalue(role))
    path = reverse("items:index", args=[club.slug])
    with sync_playwright() as pw:
        browser, page = open_page(pw, live_server, session, path, width=375, height=740)
        try:
            links = page.locator(".wm-bottom-bar-link")
            assert links.all_inner_texts() == ["Home", "Character", "Town", "Sessions", "More"]
            # Simulate missing navigation entries while keeping the More button last.
            for _ in range(5 - count):
                page.locator(".wm-bottom-bar-list > li").first.evaluate("item => item.remove()")
            for width in (375, 320, 414):
                page.set_viewport_size({"width": width, "height": 740})
                assert page.evaluate("document.documentElement.scrollWidth") <= width
                assert_even_spacing(links, width, count)

            page.set_viewport_size({"width": 1280, "height": 800})
            assert page.locator(".wm-bottom-bar").is_hidden()
            assert page.evaluate("document.documentElement.scrollWidth") <= 1280
        finally:
            browser.close()


def assert_even_spacing(links, width, count):
    boxes = links.evaluate_all("links => links.map(link => link.getBoundingClientRect())")
    assert len(boxes) == count
    for index, box in enumerate(boxes):
        assert box["width"] >= 44 and box["height"] >= 44
        assert box["left"] == pytest.approx(index * width / count, abs=1)
        assert box["right"] == pytest.approx((index + 1) * width / count, abs=1)


@pytest.mark.browser
@pytest.mark.story("U683")
@pytest.mark.parametrize("color_scheme", ["light", "dark"])
@pytest.mark.django_db(transaction=True)
def test_more_tab_computed_style_matches_home(club, player, live_server, color_scheme):
    """At 390 px, the More tab's computed style matches a non-active Home link in light and dark."""
    # Use Playwright to inspect computed styles

    # Get the session cookie for login
    session_id = session_cookie(player)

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


@pytest.mark.browser
@pytest.mark.story("U553")
@pytest.mark.django_db(transaction=True)
def test_active_tab_line_touches_top_of_bar(club, player, live_server):
    """At 390 x 844 px, the active tab's red line touches the top border of the bar."""
    session_id = session_cookie(player)

    with sync_playwright() as pw:
        browser, page = open_page(
            pw, live_server, session_id, f"/c/{club.slug}/", width=390, height=844
        )
        try:
            rects = page.evaluate(
                """() => {
                const bar = document.querySelector(".wm-bottom-bar");
                const cell = document.querySelector(".wm-bottom-bar-list > li");
                const link = document.querySelector(".wm-bottom-bar-link.active");
                return {
                    bar: bar.getBoundingClientRect(),
                    cell: cell.getBoundingClientRect(),
                    link: link.getBoundingClientRect(),
                };
            }"""
            )
        finally:
            browser.close()

    cell = rects["cell"]
    link = rects["link"]
    # The link fills its cell now, so the red line (::before at top: 0) meets
    # the cell's top, which is the bar's top border.
    assert abs(link["top"] - cell["top"]) < 0.5
    # The line spans the whole tab.
    assert abs(link["left"] - cell["left"]) < 0.5
    assert abs(link["width"] - cell["width"]) < 0.5
