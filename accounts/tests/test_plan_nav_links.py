import pytest
from django.urls import reverse

from accounts import navigation
from accounts.features import url_enabled
from accounts.models import Club, Membership, User
from config import plans

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1049")]

AGENT_URLS = [
    "agent_access:index",
    "agent_access:connections",
    "agent_access:batches",
    "agent_access:proposed_items",
]


def setup_club(login, plan, slug):
    owner = User.objects.create_user(f"{slug}@example.com", password="pw", plan=plan)
    club = Club.objects.create(name=f"Club {slug}", slug=slug, owner=owner)
    Membership.objects.create(user=owner, club=club, is_club_admin=True, is_game_master=True)
    return club, login(owner)


def entry_url(entry, club):
    if entry.club_required:
        return reverse(entry.url_name, args=[club.slug])
    return reverse(entry.url_name)


def test_free_menu_links_never_answer_403(login):
    club, client = setup_club(login, plans.FREE, "free")
    home = client.get(reverse("club_home", args=[club.slug])).content.decode()
    for name in AGENT_URLS:
        assert reverse(name, args=[club.slug]) not in home
    for entry in navigation._entries:
        url = entry_url(entry, club)
        if url not in home:
            continue
        response = client.get(url)
        assert response.status_code != 403, entry.url_name
        assert "needs the Plus plan" not in response.content.decode(), entry.url_name


def test_plus_menu_shows_agent_links(login):
    club, client = setup_club(login, plans.PLUS, "plus")
    home = client.get(reverse("club_home", args=[club.slug])).content.decode()
    for name in AGENT_URLS:
        url = reverse(name, args=[club.slug])
        assert url in home
        assert client.get(url).status_code == 200


@pytest.mark.parametrize("name", ["agent_access:index", "agent_access:proposed_items"])
def test_free_direct_visit_keeps_needs_plus_page(login, name):
    club, client = setup_club(login, plans.FREE, "free")
    response = client.get(reverse(name, args=[club.slug]))
    assert response.status_code == 403
    assert "needs the Plus plan" in response.content.decode()


def test_url_enabled_plan_gate():
    owner = User.objects.create_user("o@example.com", password="pw", plan=plans.FREE)
    club = Club.objects.create(name="C", slug="c", owner=owner)
    assert not url_enabled(club, "agent_access:index")
    assert url_enabled(None, "agent_access:index")
