import pytest
from bs4 import BeautifulSoup
from django.urls import reverse
from playwright.sync_api import expect, sync_playwright

STORY = "U1764"

PRINT = ["Print item cards", "Print slip", "Year in review", "Table sheet"]
MORE = [
    "Choices and history",
    "Classes and level history",
    "Mark as dead",
    "Archive",
]
OWNER = ["Edit", "History", "What if?", "Print", "More"]
GM = ["Edit", "Adjust", "Consume", "Move coins and items", "History", "What if?", "Print", "More"]
ADMIN = [
    "Edit",
    "Adjust",
    "Consume",
    "Move coins and items",
    "Give this character to another member",
    "History",
    "What if?",
    "Print",
    "More",
]


@pytest.fixture
def url(club, character):
    return reverse("characters:detail", args=[club.slug, character.pk])


def _toolbar_labels(html):
    toolbar = BeautifulSoup(html, "html.parser").select_one('[role="toolbar"]')
    labels = []
    for el in toolbar.find_all(["a", "button"], recursive=True):
        if el.find_parent("ul", class_="dropdown-menu"):
            continue
        labels.append(" ".join(el.get_text().split()))
    return labels


@pytest.mark.django_db
@pytest.mark.story(STORY)
@pytest.mark.parametrize("who", ["player", "game_master"])
def test_sheet_comes_before_the_button_block(request, login, url, who):
    html = login(request.getfixturevalue(who)).get(url).content.decode()
    back = html.index("Back to character")
    assert back < html.index("<h1") < html.index('role="tablist"') < html.index("</article>")
    assert html.index("</article>") < html.index('role="toolbar"')
    assert html.index("Manage this character") > html.index("</article>")
    assert "no-print" in html[html.index('class="wm-sheet-manage') :][:80]


@pytest.mark.django_db
@pytest.mark.story(STORY)
@pytest.mark.parametrize(
    ("who", "expected"),
    [("player", OWNER), ("game_master", GM), ("club_admin", ADMIN)],
)
def test_each_role_sees_the_same_buttons(request, login, url, who, expected):
    html = login(request.getfixturevalue(who)).get(url).content.decode()
    assert _toolbar_labels(html) == expected


@pytest.mark.django_db
@pytest.mark.story(STORY)
def test_viewer_who_cannot_see_the_sheet_gets_no_buttons(login, url, other_player):
    html = login(other_player).get(url).content.decode()
    assert 'role="toolbar"' not in html
    assert "Manage this character" not in html


@pytest.mark.browser
@pytest.mark.django_db(transaction=True)
@pytest.mark.story(STORY)
def test_name_visible_on_phone_and_tab_switch_keeps_buttons(
    live_server, login, player, club, character
):
    client = login(player)
    url = live_server.url + reverse("characters:detail", args=[club.slug, character.pk])
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 375, "height": 667})
        page.context.add_cookies(
            [{"name": "sessionid", "value": client.cookies["sessionid"].value, "url": url}]
        )
        page.goto(url)
        expect(page.locator("article h1")).to_be_in_viewport()
        assert page.evaluate("window.scrollY") == 0
        for width in (320, 375, 414):
            page.set_viewport_size({"width": width, "height": 667})
            assert page.evaluate(
                "document.documentElement.scrollWidth <= document.documentElement.clientWidth"
            ), width
        toolbar = page.get_by_role("toolbar", name="Sheet actions")
        toolbar.evaluate("el => { el.dataset.marker = 'same'; }")
        tabs = page.get_by_role("tablist", name="Sheet sections").get_by_role("tab")
        tabs.nth(1).click()
        expect(tabs.nth(1)).to_have_attribute("aria-selected", "true")
        expect(page.get_by_role("toolbar", name="Sheet actions")).to_have_attribute(
            "data-marker", "same"
        )
        browser.close()
