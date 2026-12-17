"""Bottom bar on phones (U553).

The bar renders on signed-in club pages, below 768 px in CSS. These unit
tests check the markup the server sends: the five items in order, the allow
list (no Stats), feature gating, active states, and the More button.
"""

import pytest
from django.test import Client
from django.urls import reverse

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
