"""The GM home shows my recent links (U573)."""

import pytest
from django.urls import reverse

from accounts.recent_links import MAX_RECENT, session_key

pytestmark = [pytest.mark.django_db, pytest.mark.story("U573")]


def home_url(club):
    return reverse("club_home", args=[club.slug])


def stored(client, club):
    return client.session.get(session_key(club.slug), [])


def visit_ok(client, club, name):
    response = client.get(reverse(name, args=[club.slug]))
    assert response.status_code == 200, name
    return response


def test_visits_are_recorded_newest_first(login, club, game_master):
    client = login(game_master)
    for name in ("map:index", "quests:index"):
        visit_ok(client, club, name)
    assert stored(client, club) == ["quests:index", "map:index"]
    visit_ok(client, club, "map:index")
    assert stored(client, club) == ["map:index", "quests:index"]


def test_keeps_only_last_six(login, club, game_master):
    client = login(game_master)
    session = client.session
    session[session_key(club.slug)] = [f"n{i}" for i in range(MAX_RECENT)]
    session.save()
    visit_ok(client, club, "map:index")
    names = stored(client, club)
    assert len(names) == MAX_RECENT
    assert names[0] == "map:index"
    assert "n5" not in names


def test_not_recorded(login, club, game_master, client):
    c = login(game_master)
    c.get(home_url(club))
    c.get(reverse("map:index", args=[club.slug]), HTTP_HX_REQUEST="true")
    c.post(reverse("map:index", args=[club.slug]))
    c.get(reverse("map:index", args=["no-such-club"]))
    assert stored(c, club) == []
    client.get(reverse("map:index", args=[club.slug]))
    assert session_key(club.slug) not in client.session


def test_home_shows_recent_between_pinned_and_all_tools(login, club, game_master):
    client = login(game_master)
    visit_ok(client, club, "map:index")
    body = client.get(home_url(club)).content.decode()
    assert body.index('id="home-pinned"') < body.index('id="home-recent"')
    assert body.index('id="home-recent"') < body.index('class="wm-home-tools"')
    start = body.index('id="home-recent"')
    assert reverse("map:index", args=[club.slug]) in body[start : body.index("</section>", start)]


def test_no_section_when_empty(login, club, game_master):
    body = login(game_master).get(home_url(club)).content.decode()
    assert 'id="home-recent"' not in body


def test_hidden_links_are_dropped(login, club, game_master, club_features_off):
    client = login(game_master)
    session = client.session
    session[session_key(club.slug)] = ["map:index", "no_such:name", "quests:index"]
    session.save()
    club_features_off(club, "quests")
    body = client.get(home_url(club)).content.decode()
    start = body.index('id="home-recent"')
    section = body[start : body.index("</section>", start)]
    assert reverse("map:index", args=[club.slug]) in section
    assert reverse("quests:index", args=[club.slug]) not in section


def test_scoped_per_club(login, club, other_club, game_master):
    from accounts.models import Membership

    Membership.objects.create(user=game_master, club=other_club, is_game_master=True)
    client = login(game_master)
    visit_ok(client, other_club, "map:index")
    assert stored(client, club) == []
    body = client.get(home_url(club)).content.decode()
    assert 'id="home-recent"' not in body
