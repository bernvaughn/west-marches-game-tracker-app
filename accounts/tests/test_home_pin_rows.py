"""Pinned and All tools rows sit on one line with a real pin icon (U572)."""

import pytest
from bs4 import BeautifulSoup
from django.urls import reverse

pytestmark = [pytest.mark.django_db, pytest.mark.story("U572")]

NAMES = ["map:index", "quests:index", "characters:mine"]


def pin_all(client, club, names):
    for name in names:
        client.post(
            reverse("accounts:home_pin", args=[club.slug]),
            {"url_name": name},
            HTTP_HX_REQUEST="true",
        )


def soup(response):
    return BeautifulSoup(response.content.decode(), "html.parser")


def pinned_rows(page):
    return page.select("#home-pinned ol > li")


def test_headings_use_the_pin_angle_icon(login, club, game_master):
    client = login(game_master)
    body = client.get(reverse("club_home", args=[club.slug])).content.decode()
    assert "#pin-angle" in body
    assert "#pushpin" not in body
    pin_all(client, club, NAMES[:1])
    body = client.get(reverse("club_home", args=[club.slug])).content.decode()
    assert "#pin-angle" in body
    assert "#pushpin" not in body


def test_middle_row_uses_one_actions_dropdown(login, club, game_master):
    client = login(game_master)
    pin_all(client, club, NAMES)
    rows = pinned_rows(soup(client.get(reverse("club_home", args=[club.slug]))))
    assert len(rows) == 3
    first, middle, last = rows
    toggles = middle.select("button.dropdown-toggle")
    assert [t.get_text(strip=True) for t in toggles] == ["Actions"]
    items = [b.get_text(strip=True) for b in middle.select(".dropdown-menu button")]
    assert items == ["Move up", "Move down", "Unpin"]
    for row, labels in ((first, ["Move down", "Unpin"]), (last, ["Move up", "Unpin"])):
        assert not row.select(".dropdown-toggle")
        assert [b.get_text(strip=True) for b in row.select("button")] == labels


def test_single_pin_has_only_unpin(login, club, game_master):
    client = login(game_master)
    pin_all(client, club, NAMES[:1])
    (row,) = pinned_rows(soup(client.get(reverse("club_home", args=[club.slug]))))
    assert not row.select(".dropdown-toggle")
    assert [b.get_text(strip=True) for b in row.select("button")] == ["Unpin"]


def test_tool_row_has_one_inline_pin_button(login, club, game_master):
    client = login(game_master)
    page = soup(client.get(reverse("club_home", args=[club.slug])))
    row = page.select_one("#tool-mapindex")
    buttons = row.select(".wm-inline-form button")
    assert [b.get_text(strip=True) for b in buttons] == ["Pin"]
    pin_all(client, club, NAMES[:1])
    page = soup(client.get(reverse("club_home", args=[club.slug])))
    buttons = page.select_one("#tool-mapindex").select(".wm-inline-form button")
    assert [b.get_text(strip=True) for b in buttons] == ["Unpin"]


def test_move_response_autofocuses_the_moved_link_only(login, club, game_master):
    client = login(game_master)
    pin_all(client, club, NAMES)
    response = client.post(
        reverse("accounts:home_pin_move", args=[club.slug]),
        {"url_name": NAMES[1], "direction": "up"},
        HTTP_HX_REQUEST="true",
    )
    focused = soup(response).select("[autofocus]")
    assert len(focused) == 1
    assert focused[0]["href"] == reverse("quests:index", args=[club.slug])
    full = client.get(reverse("club_home", args=[club.slug])).content.decode()
    assert "autofocus" not in full
