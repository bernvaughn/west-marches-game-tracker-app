import pytest
from bs4 import BeautifulSoup
from django.test import RequestFactory
from django.urls import reverse

from accounts import invites
from accounts.models import User
from accounts.templatetags.invites_tags import invites_tabs

pytestmark = [pytest.mark.django_db, pytest.mark.story("U651")]

PAGES = [
    ("accounts:whitelist", "Add by email"),
    ("invites:links", "Links"),
    ("invites:requests", "Waiting"),
]


def _soup(login, user, club, name):
    r = login(user).get(reverse(name, args=[club.slug]))
    assert r.status_code == 200
    return BeautifulSoup(r.content, "html.parser")


@pytest.mark.parametrize(("name", "active"), PAGES)
def test_each_page_shows_tabs_with_active_mark(club, club_admin, login, name, active):
    soup = _soup(login, club_admin, club, name)
    assert soup.find("h1").get_text(strip=True) == "Invites"
    nav = soup.select_one("nav.wm-tab-nav")
    labels = [a.get_text(" ", strip=True) for a in nav.select("a")]
    assert [x.split(" ")[0] for x in labels][0] == "Add"
    assert any(x.startswith("Links") for x in labels)
    assert any(x.startswith("Waiting") for x in labels)
    current = nav.select("a[aria-current=page]")
    assert len(current) == 1
    assert current[0].get_text(" ", strip=True).startswith(active)


def test_waiting_tab_counts_pending_link_requests(club, club_admin, login):
    link = invites.create_link(club, created_by=club_admin, label="Flyer")
    user = User.objects.create_user("ada@example.com", password="pw", display_name="Ada")
    invites.request_to_join(link, user)
    nav = _soup(login, club_admin, club, "accounts:whitelist").select_one("nav.wm-tab-nav")
    waiting = [a for a in nav.select("a") if a.get_text().strip().startswith("Waiting")][0]
    assert waiting.get_text(" ", strip=True) == "Waiting 1"


def _ctx(user, club):
    request = RequestFactory().get("/")
    request.user = user
    return {"request": request, "club": club}


def test_links_tab_hidden_in_demo_mode(club, club_admin, settings):
    settings.DEMO_MODE = True
    tabs = invites_tabs(_ctx(club_admin, club), "email")
    assert [t["label"] for t in tabs] == ["Add by email", "Waiting"]


def test_tabs_empty_for_game_master(club, game_master):
    assert invites_tabs(_ctx(game_master, club), "email") == []
