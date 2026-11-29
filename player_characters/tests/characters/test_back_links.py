import pytest
from bs4 import BeautifulSoup
from django.urls import reverse

pytestmark = [pytest.mark.django_db, pytest.mark.story("U14"), pytest.mark.story("U7")]


def url(club, character, name):
    return reverse(f"characters:{name}", kwargs={"club_slug": club.slug, "pk": character.pk})


def sheet_url(club, character):
    return reverse("characters:detail", kwargs={"club_slug": club.slug, "pk": character.pk})


def _assert_back_link_before_h1(html, expected_href, expected_label):
    soup = BeautifulSoup(html, "html.parser")
    back_links = [
        a for a in soup.select(".wm-back-link") if expected_label in a.get_text(" ", strip=True)
    ]
    assert back_links, f"no back link labelled {expected_label!r}"
    back = back_links[0]
    assert back.get("href") == expected_href
    h1s = soup.find_all("h1")
    assert len(h1s) == 1, f"expected exactly one h1, found {len(h1s)}"
    all_tags = soup.find_all()
    assert all_tags.index(back) < all_tags.index(h1s[0]), "back link must come before the h1"
    primary = soup.select(".btn-primary")
    assert len(primary) == 1, f"expected exactly one btn-primary, found {len(primary)}"


@pytest.mark.story("U14")
def test_adjust_has_back_to_sheet(login, game_master, club, character):
    c = login(game_master)
    resp = c.get(url(club, character, "adjust"))
    assert resp.status_code == 200
    _assert_back_link_before_h1(resp.content.decode(), sheet_url(club, character), "Back to sheet")


@pytest.mark.story("U7")
def test_consume_has_back_to_sheet(login, game_master, club, character):
    c = login(game_master)
    resp = c.get(url(club, character, "consume"))
    assert resp.status_code == 200
    _assert_back_link_before_h1(resp.content.decode(), sheet_url(club, character), "Back to sheet")
