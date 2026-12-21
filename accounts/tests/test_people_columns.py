import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from accounts.models import Membership
from play_sessions.models import SessionAttendance
from player_characters.models import Character

from .test_activity import ago, member, played, session

pytestmark = [pytest.mark.django_db, pytest.mark.story("U657")]


@pytest.fixture
def admin(club):
    return member(club, "boss", is_club_admin=True)


def get(client, club, user, **params):
    client.force_login(user)
    return client.get(reverse("accounts:index", args=[club.slug]), params)


def names(response):
    return [m.user.display_name for m in response.context["members"]]


def test_last_played_is_the_newest_counted_session(club, admin, client):
    a = member(club, "ann")
    played(club, a, session(club, 20))
    c2 = Character.objects.create(club=club, owner=a, name="second")
    newest_played = session(club, 10)
    SessionAttendance.objects.create(session=newest_played, character=c2, played=True)
    SessionAttendance.objects.create(session=session(club, 2), character=c2, played=False)
    cancelled = session(club, 1)
    cancelled.cancelled = True
    cancelled.save()
    SessionAttendance.objects.create(session=cancelled, character=c2, played=True)
    member(club, "bob")
    r = get(client, club, admin.user)
    rows = {m.user.display_name: m for m in r.context["members"]}
    assert rows["ann"].last_played == newest_played.starts_at
    assert rows["bob"].last_played is None
    assert "Never" in r.content.decode()


def test_search_by_name_and_email(club, admin, client):
    member(club, "Carla")
    member(club, "dave")
    assert names(get(client, club, admin.user, q="carl")) == ["Carla"]
    assert names(get(client, club, admin.user, q="dave@example")) == ["dave"]
    player = member(club, "pat")
    assert names(get(client, club, player.user, q="dave@example")) == []
    assert names(get(client, club, player.user, q="dave")) == ["dave"]


def test_sorts(club, admin, client):
    a = member(club, "ann", joined=50)
    b = member(club, "Bob", joined=60)
    member(club, "cat", joined=40)
    Membership.objects.filter(pk=admin.pk).update(created=ago(70))
    played(club, a, session(club, 10))
    played(club, b, session(club, 20))

    def order(sort, direction):
        return names(get(client, club, admin.user, sort=sort, dir=direction))

    assert order("name", "asc") == ["ann", "Bob", "boss", "cat"]
    assert order("name", "desc") == ["cat", "boss", "Bob", "ann"]
    assert order("joined", "asc") == ["boss", "Bob", "ann", "cat"]
    assert order("joined", "desc") == ["cat", "ann", "Bob", "boss"]
    asc = order("last_played", "asc")
    assert asc[:2] == ["Bob", "ann"] and set(asc[2:]) == {"boss", "cat"}
    desc = order("last_played", "desc")
    assert desc[:2] == ["ann", "Bob"] and set(desc[2:]) == {"boss", "cat"}
    r = get(client, club, admin.user, sort="joined", dir="asc")
    assert 'aria-sort="ascending"' in r.content.decode()


def test_unknown_sort_uses_the_status_default(club, admin, client):
    member(club, "zed", joined=1)
    r = get(client, club, admin.user, sort="bogus")
    assert r.status_code == 200
    assert names(r)[-1] == "zed"  # new after active


def test_cells_have_phone_labels(club, admin, client):
    html = get(client, club, admin.user).content.decode()
    assert 'data-label="Joined"' in html and 'data-label="Last played"' in html
    assert "Invites" in html


def test_query_count_is_fixed(club, admin, client):
    def count():
        client.force_login(admin.user)
        with CaptureQueriesContext(connection) as ctx:
            client.get(reverse("accounts:index", args=[club.slug]))
        return len(ctx)

    for i in range(2):
        played(club, member(club, f"p{i}"), session(club, 5 + i))
    count()  # warm one-time caches
    small = count()
    for i in range(2, 6):
        played(club, member(club, f"p{i}"), session(club, 5 + i))
    assert count() == small
